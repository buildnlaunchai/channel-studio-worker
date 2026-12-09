// What this machine can do: platform, CPU, GPU, and whether NVENC works.
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import os from 'node:os';

export const VERSION = '1.5.1';

const out = (cmd, args, timeout = 8000) => {
  try {
    const r = spawnSync(cmd, args, { encoding: 'utf8', timeout, windowsHide: true });
    return r.status === 0 ? String(r.stdout || '') : '';
  } catch { return ''; }
};

export function gpuName(platform = process.platform) {
  if (platform === 'darwin') {
    const j = out('system_profiler', ['SPDisplaysDataType', '-json'], 15000);
    try {
      const d = JSON.parse(j).SPDisplaysDataType?.[0];
      if (d) return `${d.sppci_model || d._name}${d.sppci_cores ? ` (${d.sppci_cores} cores)` : ''}`;
    } catch { /* fall through */ }
    const cpu = out('sysctl', ['-n', 'machdep.cpu.brand_string']).trim();
    return cpu.startsWith('Apple') ? `${cpu} GPU` : null;
  }
  if (platform === 'win32' || platform === 'linux') {
    const n = out('nvidia-smi', ['--query-gpu=name', '--format=csv,noheader']).trim().split(/\r?\n/)[0];
    if (n || platform === 'linux') return n || null;
    // Windows without nvidia-smi (Intel, AMD, or an NVIDIA driver without it): the display adapters.
    return pickWindowsGpu(out('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command',
      'Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name'], 15000));
  }
  return null;
}

/** The best name among Windows display adapters: a real GPU before Microsoft's basic/remote adapters. */
export function pickWindowsGpu(text) {
  const names = String(text || '').split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  const real = names.filter((n) => !/microsoft basic|remote display|parsec|virtual|indirect display|mirror/i.test(n));
  const rank = (n) => (/nvidia|geforce|rtx|gtx|quadro/i.test(n) ? 0 : /radeon|amd/i.test(n) ? 1 : 2);
  return real.sort((a, b) => rank(a) - rank(b))[0] || names[0] || null;
}

/** The ffmpeg to use for NVENC: YTCH_FFMPEG, else "ffmpeg" on PATH (null when there is none). */
export function systemFfmpeg(env = process.env) {
  const exe = env.YTCH_FFMPEG || 'ffmpeg';
  if (env.YTCH_FFMPEG && !existsSync(exe)) return null;
  return out(exe, ['-hide_banner', '-version']) ? exe : null;
}

/** NVENC only when an NVIDIA GPU is there AND the ffmpeg build has h264_nvenc. */
export function hasNvenc({ ffmpeg = systemFfmpeg(), gpu = gpuName() } = {}) {
  if (!ffmpeg || !gpu || !/nvidia|geforce|rtx|gtx|quadro|tesla/i.test(gpu)) return false;
  return /\bh264_nvenc\b/.test(out(ffmpeg, ['-hide_banner', '-encoders']));
}

/** 1.5.0: the computer's own name, as its owner sees it ("Zahid's MacBook Pro"; a PC's name; a Linux host name). */
export function deviceName(platform = process.platform) {
  let n = '';
  if (platform === 'darwin') n = out('scutil', ['--get', 'ComputerName']).trim();
  if (!n && platform === 'win32') n = String(process.env.COMPUTERNAME || '').trim();
  if (!n) n = os.hostname().replace(/\.local$/i, '').trim();
  n = n.replace(/[\u0000-\u001f\u007f]/g, '').trim();
  return n ? n.slice(0, 60) : null;
}

export function detect({ platform = process.platform } = {}) {
  const cpus = os.cpus();
  const gpu = gpuName(platform);
  const ffmpeg = platform === 'win32' || platform === 'linux' ? systemFfmpeg() : null;
  return {
    version: VERSION,
    platform,
    device_name: deviceName(platform),
    arch: process.arch,
    cpus: cpus.length,
    cpu_model: (cpus[0]?.model || '').trim() || null,
    gpu,
    node: process.version,
    nvenc: platform === 'darwin' ? false : hasNvenc({ ffmpeg, gpu }),
    ffmpeg,
  };
}

/** "Mac" / "PC" / "Linux machine" — what the Hub panel calls this machine. */
export const machineWord = (platform) => (platform === 'darwin' ? 'Mac' : platform === 'win32' ? 'PC' : 'Linux machine');
