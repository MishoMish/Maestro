#include "input.h"
#include "config.h"

static uint32_t lastKeyScan, lastKnobScan, candidateSince;
static int8_t candidate = -1, held = -1, pendingKey = -1;
static uint8_t candidateReads;
static uint32_t pendingTime;
static uint16_t knobValue;
static uint8_t tick;

#ifdef MAESTRO_SELFTEST
// The real ADC still runs, so timing stays real, but a scripted player supplies the values.
extern int selftestKeys, selftestKnob;
static int inputRead(uint8_t pin) {
  analogRead(pin);
  return pin == PIN_KEYS ? selftestKeys : selftestKnob;
}
#else
#define inputRead analogRead
#endif

static int8_t decodeKey(int value) {
  int level = (value + KEY_STEP / 2) / KEY_STEP;  // 0 = none, 8 = key 1
  if (level < 1) return -1;
  if (level > 8) level = 8;
  return 8 - level;
}

static uint16_t readKnobRaw() {
  int value = inputRead(PIN_KNOB);
  return KNOB_REVERSED ? 1023 - value : value;
}

// Lower edge of item in a list of count items: halfway between its centre and the one before.
static int16_t edgeOf(uint8_t item, uint8_t count) {
  int32_t span = (int32_t)KNOB_LAST_MARK - KNOB_FIRST_MARK;
  return KNOB_FIRST_MARK + ((int32_t)item * 2 - 1) * span / ((int32_t)(count - 1) * 2);
}

uint16_t knobCentre(uint8_t item, uint8_t count) {
  if (count < 2) return 512;
  return KNOB_FIRST_MARK + (uint32_t)item * (KNOB_LAST_MARK - KNOB_FIRST_MARK) / (count - 1);
}

// Item of value in a list of count items, sticking to current near a boundary.
static uint8_t zoneOf(uint16_t value, uint8_t count, uint8_t current) {
  if (count < 2) return 0;
  if (current < count) {
    bool aboveLow = current == 0 || (int16_t)value >= edgeOf(current, count) - KNOB_HYSTERESIS;
    bool belowHigh = current == count - 1 || (int16_t)value < edgeOf(current + 1, count) + KNOB_HYSTERESIS;
    if (aboveLow && belowHigh) return current;
  }
  uint8_t item = 0;
  while (item < count - 1 && (int16_t)value >= edgeOf(item + 1, count)) item++;
  return item;
}

void inputBegin() {
  knobValue = readKnobRaw();
  tick = zoneOf(knobValue, KNOB_TICKS, 255);
}

void inputUpdate(uint32_t now) {
  if (now - lastKeyScan >= KEY_SCAN_MS) {
    lastKeyScan = now;
    int8_t key = decodeKey(inputRead(PIN_KEYS));
    if (key == candidate) {
      if (candidateReads < 255) candidateReads++;
    } else {
      candidate = key;
      candidateReads = 1;
      candidateSince = now;
    }
    if (candidateReads == KEY_STABLE_READS) {
      if (candidate < 0) {
        held = -1;
      } else if (held < 0) {       // a new press needs a full release first
        held = candidate;
        pendingKey = candidate;
        pendingTime = candidateSince;
      }
    }
  }
  if (now - lastKnobScan >= KNOB_SCAN_MS) {
    lastKnobScan = now;
    knobValue = (knobValue * 3 + readKnobRaw() + 2) / 4;
    tick = zoneOf(knobValue, KNOB_TICKS, tick);
  }
}

bool keyTakePress(uint8_t& key, uint32_t& time) {
  if (pendingKey < 0) return false;
  key = pendingKey;
  time = pendingTime;
  pendingKey = -1;
  return true;
}

void keyClearPress() { pendingKey = -1; }
int8_t keyHeld() { return held; }
uint8_t knobTick() { return tick; }
uint8_t knobItem(uint8_t count, uint8_t current) { return zoneOf(knobValue, count, current); }
