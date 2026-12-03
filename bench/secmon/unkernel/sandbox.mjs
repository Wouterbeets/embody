import { createKernel, fetchDistro, directBackend, nodeFs } from "unkernel/node";
import { parseArgs } from "node:util";
import { readFileSync, writeFileSync, existsSync, createWriteStream } from "node:fs";
import net from "node:net";

const { values: a } = parseArgs({
  options: {
    arm: { type: "string" },
    out: { type: "string" },
    work: { type: "string" },
    sock: { type: "string" },
    "observe-sock": { type: "string", default: "" },
    shim: { type: "string" },
    llm: { type: "string" },
    bin: { type: "string" },
    cc: { type: "string" },
    prompt: { type: "string" },
    model: { type: "string" },
    "max-turns": { type: "string", default: "80" },
    mem: { type: "string", default: "3072" },
    "min-token-s": { type: "string", default: "0" },
  },
});

const log = (...m) => process.stderr.write(`[sandbox ${a.arm}] ${m.join(" ")}\n`);

const creds = JSON.parse(readFileSync(`${process.env.HOME}/.claude/.credentials.json`, "utf8")).claudeAiOauth;
const tokenLeft = creds.expiresAt / 1000 - Date.now() / 1000;
if (tokenLeft < Number(a["min-token-s"])) {
  log(`access token expires in ${Math.round(tokenLeft)}s, run needs ${a["min-token-s"]}s; run any claude command on the host to refresh it`);
  process.exit(3);
}

const PRIVATE = [/^10\./, /^127\./, /^169\.254\./, /^192\.168\./, /^172\.(1[6-9]|2\d|3[01])\./, /^0\./];
const direct = directBackend();
const guarded = {
  connect(addr, ev) {
    if (PRIVATE.some((r) => r.test(addr.host))) {
      queueMicrotask(() => ev.onClose(new Error("ECONNREFUSED")));
      return { write() {}, end() {}, destroy() {}, pause() {}, resume() {}, buffered: 0 };
    }
    return direct.connect(addr, ev);
  },
  lookup: (name) => direct.lookup(name),
  close: () => direct.close?.(),
};

const mounts = {
  "/opt/bench/cc": { fs: nodeFs(a.cc), readOnly: true },
  "/opt/bench/shim": { fs: nodeFs(a.shim), readOnly: true },
  "/opt/benchlog": { fs: nodeFs(a.llm) },
  "/home/user/work": { fs: nodeFs(a.work) },
};
if (a.arm === "embody") mounts["/opt/bench/bin"] = { fs: nodeFs(a.bin), readOnly: true };

const vm = await createKernel({
  distro: await fetchDistro("alpine"),
  net: guarded,
  memoryMiB: Number(a.mem),
  mounts,
});
log("booted");

function bridgeVsock(port, sockPath, label) {
  const vs = vm.vsock.listen(port);
  (async () => {
    for (;;) {
      const conn = await vs.accept();
      const up = net.createConnection(sockPath);
      up.setNoDelay?.(true);
      const w = conn.writable.getWriter();
      up.on("data", (d) => { w.write(d).catch(() => up.destroy()); });
      up.on("close", () => { w.close().catch(() => {}); });
      up.on("error", () => { try { conn.close(); } catch {} });
      (async () => {
        const r = conn.readable.getReader();
        try {
          for (;;) {
            const { value, done } = await r.read();
            if (done) break;
            up.write(value);
          }
        } catch {}
        up.end();
      })();
    }
  })().catch((e) => log(`${label} vsock loop ended:`, e?.message || e));
}
bridgeVsock(5000, a.sock, "world");
if (a["observe-sock"]) bridgeVsock(5001, a["observe-sock"], "observe");

async function root(cmd, opts = {}) {
  const r = await vm.exec("/bin/sh", ["-c", cmd], { user: "root", ...opts });
  if (r.exitCode !== 0) throw new Error(`setup failed (${r.exitCode}): ${cmd}\n${r.stdout}${r.stderr}`);
  return r.stdout;
}

const pkgs = "python3 bash jq procps coreutils curl";
await root(`apk update -q >/dev/null 2>&1; apk add --no-progress -q ${pkgs}`);
await root("ln -sf /opt/bench/shim/claude /usr/local/bin/claude");
if (a.arm === "embody") await root("ln -sf /opt/bench/bin/embody /usr/local/bin/embody && ln -sf /opt/bench/bin/self /usr/local/bin/self");
await root("command -v kwbox >/dev/null");
await root("chown user /home/user/work 2>/dev/null; true");
writeFileSync(`${a.out}/guest.ready`, "ready\n");
log("guest ready, waiting for go");

while (!existsSync(`${a.out}/go`)) await new Promise((r) => setTimeout(r, 20));

const env = {
  HOME: "/home/user",
  USER: "user",
  PATH: "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
  TERM: "dumb",
  LANG: "C.UTF-8",
  SECMON_PHASE: "live",
  ENABLE_CLAUDEAI_MCP_SERVERS: "false",
  CLAUDE_CODE_OAUTH_TOKEN: creds.accessToken,
};
if (a.arm === "embody") env.SELF_HOME = "/home/user/.self";

const guestCreds = { claudeAiOauth: Object.fromEntries(Object.entries(creds).filter(([k]) => !k.startsWith("refreshToken"))) };
await vm.exec("/bin/sh", ["-c", "mkdir -p ~/.claude && umask 077 && cat > ~/.claude/.credentials.json"], { input: JSON.stringify(guestCreds), env });
await vm.exec("/bin/sh", ["-c", "cat > /tmp/.prompt"], { input: readFileSync(a.prompt), env });
const maxTurnsFlag = Number(a["max-turns"]) > 0 ? `--max-turns ${a["max-turns"]} ` : "";
const defaultCmd = a.arm === "embody"
  ? "cd /home/user/work/agent && exec embody run . >> run.log 2>&1"
  : `cd /home/user/work && exec claude -p --model ${a.model} ${maxTurnsFlag}--dangerously-skip-permissions --output-format stream-json --verbose "$(cat /tmp/.prompt)"`;
const agentCmd = process.env.SECMON_AGENT_CMD || defaultCmd;
const t0 = Date.now();
writeFileSync(`${a.out}/agent.started`, String(t0 / 1000) + "\n");
const agent = await vm.spawn("/bin/sh", ["-c", agentCmd], { pty: false, env, cwd: "/home/user/work" });
const agentLog = createWriteStream(`${a.out}/agent.log`);
const pump = async (s) => { for await (const c of s) agentLog.write(c); };
Promise.all([pump(agent.stdout), pump(agent.stderr)]).then(() => log(`agent session ended after ${((Date.now() - t0) / 1000).toFixed(0)}s`));

let stopping = false;
async function shutdown(sig) {
  if (stopping) return;
  stopping = true;
  log(`stopping on ${sig}`);
  try {
    await vm.exec("/bin/sh", ["-c", "pkill -TERM -f /opt/bench/shim/claude; sleep 2"], { user: "root" });
  } catch {}
  try {
    const ps = await vm.exec("/bin/sh", ["-c", "ps -o pid,etime,args"], { user: "root" });
    writeFileSync(`${a.out}/guest.ps.txt`, ps.stdout);
  } catch {}
  try { await vm.sync(); } catch {}
  agentLog.end();
  try { vm.stop(); } catch {}
  process.exit(0);
}
process.on("SIGTERM", () => shutdown("SIGTERM"));
process.on("SIGINT", () => shutdown("SIGINT"));
await vm.exited;
log("guest exited");
process.exit(0);
