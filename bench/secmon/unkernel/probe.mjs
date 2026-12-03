import { createKernel, fetchDistro, directBackend, nodeFs } from "unkernel/node";

const t0 = Date.now();
const el = () => ((Date.now() - t0) / 1000).toFixed(1) + "s";
const vm = await createKernel({
  distro: await fetchDistro("alpine"),
  net: directBackend(),
  memoryMiB: Number(process.env.MEM || 2048),
  mounts: { "/opt/cc": { fs: nodeFs(new URL("./dl/cc/package", import.meta.url).pathname), readOnly: true } },
});
console.log("booted", el());

async function run(label, cmd, opts = {}) {
  const s = Date.now();
  const r = await vm.exec("/bin/sh", ["-c", cmd], opts);
  console.log(`[${label}] ${((Date.now() - s) / 1000).toFixed(1)}s rc=${r.exitCode}\n${(r.stdout + r.stderr).slice(-1500)}`);
  return r;
}

await run("uname", "uname -a; free -m; nproc");
import { readFileSync } from "node:fs";
await run("creds", "mkdir -p ~/.claude && cat > ~/.claude/.credentials.json && chmod 600 ~/.claude/.credentials.json && echo ok", { input: readFileSync(process.env.HOME + "/.claude/.credentials.json") });
await run("apk", "sudo apk update -q 2>&1 | tail -1; sudo apk add --no-progress -q python3 bash jq procps coreutils libgcc libstdc++ 2>&1; cat /etc/apk/repositories | tail -3; python3 --version");
await run("ldd", "ldd /opt/cc/claude 2>&1 | head");
await run("version", "/opt/cc/claude --version");
await run("p", "cd /tmp && /opt/cc/claude -p --model claude-sonnet-5-5 --dangerously-skip-permissions --output-format json 'run: python3 -c \"print(6*7)\" and reply with only the output' | head -c 600");
await run("pyloop", "python3 -c 'import time,json;t=time.perf_counter();[json.loads(json.dumps({\"a\":i})) for i in range(20000)];print(\"20k json roundtrips\",round(time.perf_counter()-t,3),\"s\")'");
await vm.exec("/bin/sh", ["-c", "sudo poweroff"]).catch(() => {});
console.log("done", el());
process.exit(0);
