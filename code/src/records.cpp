#include "records.h"
#include <EEPROM.h>
#include "melodies_data.h"

// Layout: 1 version byte, then 3 bytes per record. The version depends on the
// number of songs, so a different layout clears the records instead of misreading them.
static const uint8_t RECORD_COUNT = SONG_COUNT * 3 + 1;
static const uint8_t RECORD_VERSION = 0x40 + SONG_COUNT;

static_assert(sizeof(Record) == 3, "the EEPROM layout stores 3 bytes per record");

static int addressOf(uint8_t index) { return 1 + index * 3; }

void recordsBegin() {
  if (EEPROM.read(0) != RECORD_VERSION) recordsClear();
}

Record recordGet(uint8_t index) {
  Record record;
  EEPROM.get(addressOf(index), record);
  return record;
}

void recordUpdate(uint8_t index, uint16_t points, uint8_t level) {
  Record best = recordGet(index);
  if (points > best.points) best.points = points;
  if (level > best.level) best.level = level;
  EEPROM.put(addressOf(index), best);   // writes only the bytes that changed
}

void recordsClear() {
  for (uint8_t i = 0; i < RECORD_COUNT * 3; i++) EEPROM.update(1 + i, 0);
  EEPROM.update(0, RECORD_VERSION);
}
