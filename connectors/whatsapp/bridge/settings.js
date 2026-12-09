// The bridge's knobs: command-line flags first, then the environment the engine passes (bridge_proc.py).
import path from 'path';

const argv = process.argv.slice(2);

function flag(name, fallback) {
  const at = argv.indexOf(`--${name}`);
  return at >= 0 && argv[at + 1] ? argv[at + 1] : fallback;
}

function intEnv(name, fallback) {
  const n = parseInt(process.env[name] || '', 10);
  return Number.isFinite(n) ? n : fallback;
}

const home = process.env.HOME || '.';

export const PORT = parseInt(flag('port', '3111'), 10);
export const SESSION_DIR = flag('session', path.join(home, '.zaelar', 'whatsapp', 'session'));

// How this linked device is named on the person's phone. WhatsApp records it once, when the device is paired.
export const DEVICE_NAME = process.env.ZAELAR_DEVICE_NAME || 'Zaelar';

// Where received media is written: the engine points all three at the messaging widget's data directory.
export const MEDIA_DIRS = {
  image: process.env.ZAELAR_IMAGE_CACHE_DIR || path.join(home, '.zaelar', 'image_cache'),
  document: process.env.ZAELAR_DOCUMENT_CACHE_DIR || path.join(home, '.zaelar', 'document_cache'),
  audio: process.env.ZAELAR_AUDIO_CACHE_DIR || path.join(home, '.zaelar', 'audio_cache'),
};

// A media file larger than this is not downloaded on arrival: its kind travels, the bytes stay on the phone.
// 0 means no cap.
export const MEDIA_MAX_BYTES = intEnv('ZAELAR_MEDIA_MAX_BYTES', 0);

export const MAX_TEXT = intEnv('WHATSAPP_MAX_MESSAGE_LENGTH', 4096);
export const PART_GAP_MS = intEnv('WHATSAPP_CHUNK_DELAY_MS', 300);
// One send never holds an HTTP handler forever: a media upload can hang inside the socket.
export const SEND_TIMEOUT_MS = intEnv('WHATSAPP_SEND_TIMEOUT_MS', 60000);

export const DEBUG = ['1', 'true', 'yes', 'on'].includes(String(process.env.WHATSAPP_DEBUG || '').toLowerCase());
