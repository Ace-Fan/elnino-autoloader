// Offline Payload Manager handoff after a successful jailbreak.
//
// The installer staged the firmware-patched Payload Manager NG at
// /data/elnino/pldmgr.elf. Once the chain finishes, elfldr listens on
// 127.0.0.1:9021 and its ?uri= endpoint reads local files (file:/...), so this
// handoff needs no network at all. (The upstream v0.6 elfldr POST patch drops
// firmware 14.40/14.42 support, so we keep ElNino's elfldr and the file URI.)
const HANDOFF_URI = 'file:///data/elnino/pldmgr.elf';
const ELFLDR_START_DELAY_MS = 500;

function sleep_ms(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function post_jailbreak_handoff() {
  logger.info('Waiting for elfldr, then loading the staged Payload Manager...');
  await sleep_ms(ELFLDR_START_DELAY_MS);
  const dest = 'http://127.0.0.1:9021/?uri=' + encodeURIComponent(HANDOFF_URI);
  logger.info('Payload Manager (offline handoff): ' + dest);
  try {
    window.location.href = dest;
  } catch (error) {
    logger.error('elfldr handoff failed: ' + (error && error.message ? error.message : error));
  }
}
