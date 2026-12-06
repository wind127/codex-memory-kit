// Function expression for a tool-enabled Codex desktop session. No filesystem access.
(async function collect(day, api, options) {
  if (options?.readLocalChats !== true) throw Error("未启用本机聊天读取");
  const start = Date.parse(day + "T00:00:00+08:00") / 1000;
  const end = start + 86400;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || !Number.isFinite(start) ||
      new Date((start + 28800) * 1000).toISOString().slice(0, 10) !== day ||
      end * 1000 > Date.now()) throw Error("必须是北京时间已结束的自然日");

  async function call(kind, args) {
    const result = await api["mcp__codex_app__" + kind](args);
    if (result.isError) throw Error(kind);
    return result.structuredContent || JSON.parse(result.content[0].text);
  }

  function seconds(t) {
    if (typeof t === "number") return t > 1e11 ? t / 1000 : t;
    return t ? Date.parse(t) / 1000 : NaN;
  }

  function checkCursor(cursor, used) {
    if (cursor && used.has(cursor)) throw Error("分页游标重复");
    used.add(cursor);
    return cursor;
  }

  const issues = new Set();
  const threads = new Map();
  let cursor;
  const pages = new Set();
  do {
    const p = await call("list_threads", {
      mode: "history", source: "codex", hostId: "local", archived: false, limit: 50,
      ...(cursor ? {cursor} : {})
    });
    for (const t of p.threads) {
      if (t.archived || t.isArchived) continue;
      if (!t.hostId || !t.kind || !t.id) {
        issues.add("缺少聊天来源标识");
        continue;
      }
      if (t.hostId !== "local" || t.kind !== "codex") continue;
      if (seconds(t.updatedAt) < start || seconds(t.createdAt) >= end) continue;
      if (!Number.isFinite(seconds(t.updatedAt)) || !Number.isFinite(seconds(t.createdAt))) {
        issues.add("缺少聊天时间");
        continue;
      }
      threads.set(t.id, {id: t.id, cwd: t.cwd});
    }
    cursor = checkCursor(p.nextCursor, pages);
  } while (cursor);

  let turns = 0;
  const rows = [];
  const excluded = Symbol();
  for (const thread of threads.values()) {
    const batch = [], seen = new Set(), gaps = new Set();
    let count = 0;
    async function read(args) {
      const p = await call("read_thread", {
        threadId: thread.id, hostId: "local", includeOutputs: false,
        itemLimit: 100, maxOutputCharsPerItem: 20000, ...args
      });
      if (p.thread?.archived || p.thread?.isArchived) throw excluded;
      if ((p.thread?.id && p.thread.id !== thread.id) ||
          (p.thread?.hostId && p.thread.hostId !== "local")) throw Error("来源不符");
      return p;
    }
    let cursor;
    const used = new Set();
    try {
      do {
        const p = await read({turnLimit: 4, ...(cursor ? {cursor} : {})});
        let older = false;
        for (const turn of p.turns) {
          const from = seconds(turn.startedAt), to = seconds(turn.completedAt);
          if (from >= end) continue;
          if (to < start) { older = true; continue }
          if (!Number.isFinite(from)) { gaps.add("无轮次时间"); continue }
          const items = [...turn.items], itemPages = new Set();
          let c = turn.nextItemCursor;
          while (c) {
            const q = await read({itemCursor: checkCursor(c, itemPages)});
            items.unshift(...q.items);
            c = q.nextItemCursor;
          }
          let first = true;
          for (const item of items) {
            if (item.type !== "userMessage") continue;
            let stamp = seconds(item.createdAt ?? item.timestamp);
            if (!Number.isFinite(stamp)) {
              if (!first && (from < start || to >= end || !Number.isFinite(to))) {
                gaps.add("跨日追加消息无法定位");
                continue;
              }
              stamp = from;
            }
            first = false;
            if (stamp < start || stamp >= end) continue;
            let text = item.content.filter(x => x.type === "text").map(x => x.text).join("\n").trim();
            if (!text || /^(?:<heartbeat>|<automation|Automation:|# AGENTS\.md instructions|<environment_context>|<subagent_notification>|<turn_aborted>)/i.test(text)) continue;
            if (item.truncated || item.content.some(x => x.truncated) || text.length >= 20000)
              gaps.add("内容可能截短");
            if (!turn.id || !item.id) { gaps.add("缺少消息标识"); continue }
            const key = turn.id + "/" + item.id;
            if (seen.has(key)) continue;
            seen.add(key);
            // Best effort only. Never print or persist raw rows.
            text = text.replace(/https?:\/\/\S+/gi, "[网址]").replace(
              /[\w.+-]+@[\w.-]+\.\w+|[A-Za-z0-9+/=_-]{32,}|(?:sk-|ghp_|Bearer\s+)\S+|(?:password|api[_-]?key|token|密码|密钥)\s*[:：=]\s*\S+/gi, "[已隐去]"
            );
            batch.push({cwd: thread.cwd, chat: thread.id, turn: turn.id, id: item.id, stamp, text});
          }
          if (from >= start) count++;
        }
        cursor = older && p.page.order === "newest_first"
          ? null : checkCursor(p.page.nextCursor, used);
      } while (cursor);
    } catch (err) {
      if (err === excluded) continue; // Discard even previously read pages.
      gaps.add("读取失败");
    }
    turns += count;
    rows.push(...batch);
    for (const gap of gaps) issues.add(thread.id.slice(-8) + " " + gap);
  }
  return {day, candidates: threads.size, turns, rows, issues: [...issues]};
})
