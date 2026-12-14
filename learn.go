package main

import "encoding/json"

type delivery struct {
	Account string `json:"account"`
	Events  int    `json:"events"`
	Wire    string `json:"wire"`
	Into    string `json:"into"`
}

func (c *candidate) empty() bool {
	return len(c.lines) == 0 && len(c.accounts) == 0 && c.bad == ""
}

func (d *delivery) matches(e stagedEvent, account string, count int) bool {
	return e.Name == "lesson.learned" && e.Via == "kernel" && json.Unmarshal(e.Payload, d) == nil && d.Account == account && d.Events == count
}

func (c *candidate) learning(payload json.RawMessage, lines *[][]byte) bool {
	var ask struct {
		Name    string `json:"name"`
		Account string `json:"account"`
		Intent  string `json:"intent"`
	}
	if json.Unmarshal(payload, &ask) != nil || ask.Account == "" || ask.Intent == "" {
		return false
	}
	var record []json.RawMessage
	for i, line := range *lines {
		var e stagedEvent
		if json.Unmarshal(line, &e) != nil {
			break
		}
		if e.Via == "learn:"+ask.Account {
			record = append(record, line)
			continue
		}
		var d delivery
		if !d.matches(e, ask.Account, len(record)) {
			break
		}
		if d.Wire == "" {
			wire, _ := json.Marshal(map[string]any{"name": ask.Account, "intent": ask.Intent, "record": record})
			d.Wire = string(wire)
			d.Into = ask.Name
		}
		c.accounts = append(c.accounts, d)
		c.names = append(c.names, "intent/"+ask.Name)
		*lines = (*lines)[i+1:]
		return true
	}
	c.bad = "incomplete staged account: " + ask.Account
	return true
}

func (c *candidate) apply(home string) error {
	for _, d := range c.accounts {
		args := []string{"learn"}
		if d.Into != "" {
			args = append(args, "--into", d.Into)
		}
		if _, err := self(home, []byte(d.Wire), append(args, "-")...); err != nil {
			return err
		}
	}
	if len(c.lines) == 0 {
		return nil
	}
	_, err := self(home, c.lines, "hear")
	return err
}
