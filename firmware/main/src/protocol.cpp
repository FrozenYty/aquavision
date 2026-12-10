#include <Wire.h>

#include "protocol.h"

#include "transport.h"

#include <Arduino.h>
#include <cstdlib>
#include <cstring>

#include "config.h"

namespace {

//: One line at a time. A line longer than this is dropped whole: once the buffer fills, the rest of
//: that line is discarded up to its terminator rather than its tail parsed as a command.
constexpr size_t LINE_CAPACITY = 96;

char line[LINE_CAPACITY];
size_t length = 0;

//: Set when the buffer fills; cleared at that line's terminator. While it is set, bytes are read and
//: thrown away, so the tail of an over-long line never reaches `handleLine` as a command.
bool discarding = false;

//: Set by `handleLine` when a command was applied; cleared by `poll`.
bool sawCommand = false;

bool handleResult(rig::State& state, char** cursor, uint32_t now) {
  const char* scoreText = strtok_r(nullptr, " ", cursor);
  const char* verdict = strtok_r(nullptr, " ", cursor);
  const char* reason = strtok_r(nullptr, " ", cursor);
  if (scoreText == nullptr || verdict == nullptr) {
    return false;
  }

  const int score = constrain(atoi(scoreText), 0, 100);

  // A verdict answers a capture, so it means something only while one is in flight. Accepted in any
  // other state it would invent a result for a shot that never happened, or overwrite a timeout the
  // operator has already read. Dropped silently it would leave the PC believing the rig took it, so it
  // is dropped loudly - the same reason TCP answers an unexpected segment with a reset.
  if (state.screen != rig::Screen::Capturing) {
    // A stray result is a fault, not just a log line: the panel has to say something the operator can
    // see, or a PC sending out of turn looks exactly like a rig with nothing to report.
    rig::raiseFault(state, rig::Fault::Stray, now);
    protocol::emitStrayResult(score);
    return false;
  }

  state.score = score;
  state.reason = rig::reasonFromToken(reason);
  state.frames += 1;
  state.remoteCapture = false;  // the shot the PC asked for has its verdict
  state.screen = (strcmp(verdict, "PASS") == 0) ? rig::Screen::Pass : rig::Screen::Retake;
  // The loop's own reading, not a fresh `millis()`: the expiry compares against that reading, and a stamp
  // one millisecond past it wraps the unsigned age, expiring the face on the pass it appears.
  rig::armVerdictFace(state, now);
  state.markDirty();
  return true;
}

void handleLine(rig::State& state, char* text, uint32_t now) {
  char* cursor = nullptr;
  char* verb = strtok_r(text, " ", &cursor);
  if (verb == nullptr || strcmp(verb, "CMD") != 0) {
    return;
  }
  char* command = strtok_r(nullptr, " ", &cursor);
  if (command == nullptr) {
    return;
  }

  sawCommand = true;

  if (strcmp(command, "PING") == 0) {
    protocol::emitPong();
  } else if (strcmp(command, "CAPTURE") == 0) {
    // The web page owns this capture: the panel shows CAPTURING but no `EVT TRIGGER` goes out, because
    // the frame comes through the page rather than through a button press. The verdict timer is cleared
    // like a press clears it; the timeout is suspended in `serviceCaptureTimeout` while remoteCapture.
    if (state.screen != rig::Screen::Capturing) {
      state.screen = rig::Screen::Capturing;
      state.score = -1;
      state.reason = rig::Reason::None;
      state.verdictAt = 0;
      state.remoteCapture = true;
      state.markDirty();
      protocol::emitScreen(state);
    } else {
      // A second CAPTURE while one is already in flight is the same shot; make its ownership explicit so
      // a READY still ends it.
      state.remoteCapture = true;
    }
  } else if (strcmp(command, "READY") == 0) {
    // The PC ends the verdict face or a remote capture. `verdictAt` is deliberately not cleared here: a
    // capture start is the only clear, and the expiry ignores a screen that is not PASS or RETAKE anyway.
    state.remoteCapture = false;
    state.screen = rig::Screen::Ready;
    state.markDirty();
    protocol::emitScreen(state);
  } else if (strcmp(command, "SCORE") == 0) {
    // A page-triggered still. It has no capture-in-flight ownership: the page only wants the panel
    // to show the same quality number the operator sees, so this writes a verdict face directly.
    const char* scoreText = strtok_r(nullptr, " ", &cursor);
    const char* verdict = strtok_r(nullptr, " ", &cursor);
    const char* reason = strtok_r(nullptr, " ", &cursor);
    if (scoreText != nullptr && verdict != nullptr) {
      state.score = constrain(atoi(scoreText), 0, 100);
      state.reason = rig::reasonFromToken(reason);
      state.screen = (strcmp(verdict, "PASS") == 0) ? rig::Screen::Pass : rig::Screen::Retake;
      rig::armVerdictFace(state, now);
      state.markDirty();
      protocol::emitScreen(state);
    }
  } else if (strcmp(command, "SCAN") == 0) {
    // Rescan on demand. The boot scan is the only other look at the bus, and it happens before anyone has
    // had a chance to move a wire: without this, every wiring change costs a power cycle to test.
    protocol::emitI2CScan();
  } else if (strcmp(command, "RESULT") == 0) {
    if (handleResult(state, &cursor, now)) {
      protocol::emitScreen(state);
    }
  }
}

}  // namespace

namespace protocol {

bool poll(rig::State& state, uint32_t now) {
  sawCommand = false;

  while (transport::available() > 0) {
    const char c = static_cast<char>(transport::readByte());
    if (c == '\n' || c == '\r') {
      if (discarding) {
        // The over-long line ends here. It was never parsed, and the next line starts clean.
        discarding = false;
        length = 0;
      } else if (length > 0) {
        line[length] = '\0';
        handleLine(state, line, now);
        length = 0;
      }
      continue;
    }
    if (discarding) {
      continue;
    }
    if (length < LINE_CAPACITY - 1) {
      line[length++] = c;
    } else {
      // Full: keep no more of this line, but stay on it up to the terminator. Its tail is not a
      // command, and parsing it as one is what let 96 `X`s run `CMD READY`.
      discarding = true;
      length = 0;
    }
  }

  return sawCommand;
}

void flushInput() {
  // A new subscription is a new conversation. A partial line has no terminator, so leaving it would let the
  // next session's first bytes complete a command the previous session never finished sending.
  length = 0;
  line[0] = '\0';
  // An over-long line that was still being discarded belongs to that conversation too.
  discarding = false;
}

const char* screenName(rig::Screen screen) {
  switch (screen) {
    case rig::Screen::Ready:
      return "READY";
    case rig::Screen::Capturing:
      return "CAPTURING";
    case rig::Screen::Pass:
      return "PASS";
    case rig::Screen::Retake:
      return "RETAKE";
  }
  return "UNKNOWN";
}

void emitI2CScan() {
  for (uint8_t address = 1; address < 127; ++address) {
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) {
      transport::printf("EVT I2C %02X\n", address);
    }
  }
}

void emitScreen(const rig::State& state) {
  transport::printf("EVT SCREEN %s %d\n", screenName(state.screen), state.score);
}

void emitHello() { transport::printf("EVT HELLO %s\n", cfg::FIRMWARE_VERSION); }

void emitTimeout(uint32_t millisNow) {
  transport::printf("EVT TIMEOUT %lu\n", (unsigned long)millisNow);
}

void emitStrayResult(int score) { transport::printf("EVT STRAY RESULT %d\n", score); }

void emitInvariant(rig::Screen screen, rig::Link link) {
  transport::printf("EVT INVARIANT %s %s\n", screenName(screen), rig::linkName(link));
}

void emitTrigger(uint32_t millisNow) { transport::printf("EVT TRIGGER %lu\n", (unsigned long)millisNow); }

void emitPong() { transport::printf("EVT PONG");
  transport::newline(); }

}  // namespace protocol
