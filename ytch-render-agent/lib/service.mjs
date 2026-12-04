// Keep the agent running in the background.
//   macOS: a LaunchAgent (~/Library/LaunchAgents/com.caparison.ytch-render-agent.plist):
//          starts at login, restarts if it stops, logs to the agent folder.
//          launchctl sometimes answers "Bootstrap failed: 5: Input/output error" when the old
//          copy is still stopping: we wait for it to go and try bootstrap again (3 s, twice).
//   Windows: a Task Scheduler task "ytch-render-agent" (made from an XML definition) that runs at
//          logon for this user only, with no 3-day time limit and also on battery, and
//          restarts if it stops. It runs run-agent.ps1 in a hidden PowerShell window; the agent
//          writes its own log (logs\agent.log), so nothing is redirected through PowerShell.
// The token stays in the agent's token file; nothing secret goes in the plist, the script or the task.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { homedir, userInfo } from 'node:os';
import { paths } from './config.mjs';
import { pathFor } from './util.mjs';

export const LABEL = 'com.buildnlaunchai.channel-studio-render-agent';
export const TASK = 'channel-studio-render-agent';
export const WIN_SCRIPT = 'run-agent.ps1';
export const WIN_XML = 'channel-studio-render-agent-task.xml';

const xml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const psq = (s) => `'${String(s).replace(/'/g, "''")}'`;   // a PowerShell single-quoted string

/**
 * The node to start the service with. On a Mac, Homebrew's process.execPath is inside the Cellar
 * (/opt/homebrew/Cellar/node/22.x/bin/node) and disappears with the next `brew upgrade`; the
 * /opt/homebrew/bin/node (or /usr/local/bin/node) link that points at it keeps working.
 */
export function stableNode({ platform = process.platform, execPath = process.execPath, real = realpathSync, exists = existsSync } = {}) {
  if (platform !== 'darwin') return execPath;
  let me;
  try { me = real(execPath); } catch { return execPath; }
  for (const link of ['/opt/homebrew/bin/node', '/usr/local/bin/node']) {
    try { if (exists(link) && real(link) === me) return link; } catch { /* next */ }
  }
  return execPath;
}

export function plist({ node, script, dir }) {
  const logs = paths(dir).logs;
  return `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array><string>${xml(node)}</string><string>${xml(script)}</string><string>start</string></array>
  <key>EnvironmentVariables</key>
  <dict><key>YTCH_AGENT_HOME</key><string>${xml(dir)}</string><key>YTCH_AGENT_SERVICE</key><string>1</string><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ProcessType</key><string>Interactive</string>
  <key>ThrottleInterval</key><integer>15</integer>
  <key>StandardOutPath</key><string>${xml(pathFor('darwin').join(logs, 'agent.log'))}</string>
  <key>StandardErrorPath</key><string>${xml(pathFor('darwin').join(logs, 'agent.log'))}</string>
</dict>
</plist>
`;
}

/** The PowerShell loop the Windows task runs: start the agent, start it again 15 s after it stops, except after a revoked token (exit 4). */
export function windowsScript({ node, script, dir }) {
  const P = pathFor('win32');
  const log = P.join(paths(dir, 'win32').logs, 'agent.log');
  return [
    '# ytch-render-agent: started at logon by the Windows task "ytch-render-agent" (install-service). Made by the agent; do not edit.',
    `$env:YTCH_AGENT_HOME = ${psq(dir)}`,
    `$env:YTCH_AGENT_LOG = ${psq(log)}`,
    '$env:YTCH_AGENT_SERVICE = "1"',
    'while ($true) {',
    `  & ${psq(node)} ${psq(script)} start`,
    '  if ($LASTEXITCODE -eq 4) {',
    `    Add-Content -LiteralPath ${psq(log)} -Value "The Hub did not accept the token of this computer. Get a new token in the Hub and run login again."`,
    '    break',
    '  }',
    '  Start-Sleep -Seconds 15',
    '}',
    '',
  ].join('\r\n');
}

/** The task definition (Task Scheduler 1.2 XML). user: DOMAIN\name, the one person it runs for. */
export function windowsTaskXml({ dir, user }) {
  const P = pathFor('win32');
  const ps1 = P.join(dir, WIN_SCRIPT);
  return `<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>ytch-render-agent: renders YT Channel Hub samples on this PC. Remove it with: node bin\\agent.mjs uninstall-service</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>${xml(user)}</UserId>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>${xml(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>999</Count>
    </RestartOnFailure>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>5</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>powershell.exe</Command>
      <Arguments>-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "${xml(ps1)}"</Arguments>
      <WorkingDirectory>${xml(dir)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
`;
}

/** DOMAIN\user for the task (USERDOMAIN is the PC's name for a local account). */
export const windowsUser = (env = process.env, name = (() => { try { return userInfo().username; } catch { return 'user'; } })()) =>
  `${env.USERDOMAIN ? `${env.USERDOMAIN}\\` : ''}${env.USERNAME || name}`;

/**
 * The plan for install/uninstall: {files: [{path, content, encoding?}], remove?, commands: [[cmd, ...args]],
 * ignoreFailure: [index], retry: {index: {times, waitMs, when}}, waitAfter: {index: ms}, note}.
 */
export function servicePlan({ action, platform = process.platform, node = stableNode({ platform }), script, dir, home = homedir(), uid = userInfo().uid, env = process.env }) {
  if (platform === 'darwin') {
    const P = pathFor('darwin');
    const file = P.join(home, 'Library', 'LaunchAgents', `${LABEL}.plist`);
    const domain = `gui/${uid}`;
    if (action === 'install') {
      return {
        files: [{ path: file, content: plist({ node, script, dir }) }],
        commands: [['launchctl', 'bootout', `${domain}/${LABEL}`], ['launchctl', 'bootstrap', domain, file], ['launchctl', 'enable', `${domain}/${LABEL}`]],
        ignoreFailure: [0],
        // The old copy may still be stopping after bootout: "Bootstrap failed: 5: Input/output error".
        waitAfter: { 0: 1000 },
        retry: { 1: { times: 2, waitMs: 3000, when: /Bootstrap failed: (5|37)|Input\/output error|already (loaded|bootstrapped)/i } },
        note: `Runs at login and restarts by itself. Logs: ${P.join(paths(dir).logs, 'agent.log')}. Check it: node bin/agent.mjs status. Stop: node bin/agent.mjs uninstall-service`,
      };
    }
    return { files: [], remove: [file], commands: [['launchctl', 'bootout', `${domain}/${LABEL}`]], ignoreFailure: [0], note: 'Stopped and removed.' };
  }
  if (platform === 'win32') {
    const P = pathFor('win32');
    const ps1 = P.join(dir, WIN_SCRIPT);
    const xmlFile = P.join(dir, WIN_XML);
    if (action === 'install') {
      return {
        files: [
          { path: ps1, content: windowsScript({ node, script, dir }) },
          // schtasks reads a task XML reliably only as UTF-16 with a byte-order mark.
          { path: xmlFile, content: `﻿${windowsTaskXml({ dir, user: windowsUser(env) })}`, encoding: 'utf16le' },
        ],
        commands: [['schtasks', '/End', '/TN', TASK], ['schtasks', '/Create', '/F', '/TN', TASK, '/XML', xmlFile], ['schtasks', '/Run', '/TN', TASK]],
        ignoreFailure: [0],
        waitAfter: { 0: 1000 },
        killAgent: true,
        note: `Runs at logon (hidden) and restarts by itself. Logs: ${P.join(paths(dir, 'win32').logs, 'agent.log')}. Check it: node bin\\agent.mjs status. Stop: node bin\\agent.mjs uninstall-service`,
      };
    }
    return {
      files: [], remove: [ps1, xmlFile], killAgent: true,
      commands: [['schtasks', '/End', '/TN', TASK], ['schtasks', '/Delete', '/F', '/TN', TASK]], ignoreFailure: [0, 1], note: 'Stopped and removed.',
    };
  }
  throw new Error('install-service supports macOS and Windows. On Linux, run "node bin/agent.mjs start" under systemd or tmux.');
}

const sleepSync = (ms) => { if (ms > 0) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms); };

export function applyServicePlan(plan, {
  dryRun = false, print = console.log, dir, spawnFn = spawnSync, sleepFn = sleepSync, killAgent = () => {},
} = {}) {
  if (dir && !dryRun) mkdirSync(paths(dir).logs, { recursive: true });
  for (const f of plan.files) {
    print(`${dryRun ? '[dry run] would write' : 'writing'} ${f.path}`);
    if (dryRun) { print(f.content.replace(/^﻿/, '')); continue; }
    mkdirSync(pathFor().dirname(f.path), { recursive: true });
    writeFileSync(f.path, f.content, f.encoding ? { encoding: f.encoding } : undefined);
  }
  if (plan.killAgent && !dryRun) killAgent();
  plan.commands.forEach((c, i) => {
    const retry = plan.retry?.[i];
    for (let attempt = 0; ; attempt++) {
      print(`${dryRun ? '[dry run] would run' : 'running'}: ${c.join(' ')}`);
      if (dryRun) return;
      const res = spawnFn(c[0], c.slice(1), { stdio: 'pipe', encoding: 'utf8', windowsHide: true });
      const said = `${res.stderr || ''}${res.stdout || ''}`.trim();
      if (res.status === 0 || (plan.ignoreFailure ?? []).includes(i)) break;
      if (retry && attempt < retry.times && retry.when.test(said)) {
        print(`"${c.join(' ')}" said: ${said.slice(0, 200)} — waiting ${retry.waitMs / 1000} s and trying again (${attempt + 1} of ${retry.times})`);
        sleepFn(retry.waitMs);
        continue;
      }
      throw new Error(`"${c.join(' ')}" failed: ${said.slice(0, 300)}${/Bootstrap failed: 5/.test(said) ? '\nWait 3 seconds and run install-service again (the old copy was still stopping).' : ''}`);
    }
    sleepFn(plan.waitAfter?.[i] ?? 0);
  });
  for (const r of plan.remove ?? []) {
    print(`${dryRun ? '[dry run] would remove' : 'removing'} ${r}`);
    if (!dryRun && existsSync(r)) rmSync(r);
  }
  print(plan.note);
}
