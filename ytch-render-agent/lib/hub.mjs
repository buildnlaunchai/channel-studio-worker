// The Hub client: POST {tool, args} to ytch-worker with the agent's own token.
// Only the agent tools work with this token (agent_hello, agent_claim,
// agent_progress, agent_upload_url, agent_done, agent_fail).
// 502/503/504, timeouts and dropped connections are retried; 401 is a clear
// error; the token never appears in any message.
import { redact } from './util.mjs';

export class HubError extends Error {
  constructor(status, message, payload = null) {
    super(message);
    this.status = status;
    this.payload = payload;
  }
}

export const UNAUTHORIZED = 'The Hub did not accept this agent\'s token (it was revoked, or it is wrong). In the Hub open Studio › Try a sample › Your computers › How to connect your computer, get a new token, and run "login" again.';

export function createHub({ url, token, fetchFn = fetch, waits = [1000, 2000, 4000, 8000], timeoutMs = 60000, sleepFn } = {}) {
  if (!url) throw new Error('No ytch-worker URL. Run: node bin/agent.mjs login --url <the ytch-worker URL>');
  if (!token) throw new Error('No agent token. Run: node bin/agent.mjs login (it reads the token from the keyboard).');
  const sleep = sleepFn ?? ((ms) => new Promise((r) => setTimeout(r, ms)));

  async function call(tool, args = {}) {
    let last = '';
    for (let attempt = 0; attempt <= waits.length; attempt++) {
      if (attempt) await sleep(waits[attempt - 1]);
      let res;
      try {
        res = await fetchFn(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}`, 'User-Agent': 'ytch-render-agent/1' },
          body: JSON.stringify({ tool, args }),
          signal: AbortSignal.timeout(timeoutMs),
        });
      } catch (e) {
        last = `no answer (${e?.name ?? 'error'})`;
        continue;
      }
      if (res.status === 401) throw new HubError(401, UNAUTHORIZED);
      if ([502, 503, 504].includes(res.status)) { last = `HTTP ${res.status}`; continue; }
      let payload = null;
      try { payload = await res.json(); } catch { payload = null; }
      if (!res.ok) {
        const msg = redact(payload?.error ?? `HTTP ${res.status}`, token);
        throw new HubError(res.status, msg, payload);
      }
      return payload?.result ?? null;
    }
    throw new HubError(0, `The Hub did not answer (${last}).`);
  }

  return { call };
}
