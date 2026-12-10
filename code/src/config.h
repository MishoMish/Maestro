#pragma once
#include <Arduino.h>

static const uint8_t PIN_KEYS = A0;   // all 8 keys share this pin through a resistor ladder
static const uint8_t PIN_KNOB = A1;   // the potentiometer
static const uint8_t PIN_SEED = A5;   // left floating on purpose, its noise seeds random()
static const uint8_t PIN_PIEZO = 8;
static const uint8_t LED_PINS[8] = {6, 7, 9, 10, 13, A2, A3, A4};  // Do up to high Do

// --- Note frequencies in Hz, C4 to C5 ---
static const uint16_t NOTE_HZ[8] = {262, 294, 330, 349, 392, 440, 494, 523};

// --- LED colours ---
// Not every key has every colour, so a signal only lights the keys of its colour.
static const uint8_t MASK_RED = 0b10000001;     // Do, high Do - wrong note, "no"
static const uint8_t MASK_YELLOW = 0b00100010;  // Re, La - bad rhythm
static const uint8_t MASK_GREEN = 0b01000100;   // Mi, Si - success, "yes"
static const uint8_t MASK_ALL = 0xFF;

// --- Keys ---
static const uint16_t KEY_STEP = 128;           // ladder step: key 1 reads ~1023, key 8 ~128
static const uint8_t KEY_SCAN_MS = 5;           // read A0 every 5 ms
static const uint8_t KEY_STABLE_READS = 3;      // a press counts after 3 matching reads (debounce)

// --- Potentiometer ---
static const bool KNOB_REVERSED = false;        // set to true if the menu moves the wrong way
static const uint8_t KNOB_SCAN_MS = 20;
static const uint8_t KNOB_HYSTERESIS = 20;      // stops it flickering between two items at a boundary
static const uint8_t KNOB_TICKS = 7;            // 7 items in the main menu
// A1 readings at the first and last tick marks on the panel; menu items are spread evenly
// between them. Measured on the finished device: the knob only goes from 0 to about 740,
// and reads 737 on the last mark.
static const uint16_t KNOB_FIRST_MARK = 0;
static const uint16_t KNOB_LAST_MARK = 737;

// --- Game rules ---
static const uint8_t START_LIVES = 3;
static const uint16_t REPLAY_AFTER_MS = 8000;   // no key for 8 s and the melody plays again
static const uint8_t MAX_IDLE_REPLAYS = 3;      // after 3 of those we assume nobody's playing
static const uint8_t SOUND_PERCENT = 85;        // a note sounds for 85% of its length, so repeated notes stay separate
static const uint8_t POINTS_PER_NOTE = 10;
static const uint8_t POINTS_PER_GOOD_GAP = 5;   // bonus for each note played in time
static const uint8_t POINTS_PER_LIFE_LEFT = 50; // bonus per life left after finishing a piece
static const uint8_t POINTS_PER_EAR_ANSWER = 10;
static const uint8_t EAR_START_NOTES = 3;       // Ear mode starts with Do, Mi, Sol
static const uint8_t EAR_CORRECT_TO_LEVEL = 5;  // correct answers to reach the next level
static const uint8_t MAX_LEVEL_BEEPS = 20;      // one beep per level at the end, capped at 20

// --- Timing (ms) ---
static const uint16_t PROMPT_LEAD_MS = 500;     // short pause before a melody
static const uint16_t SETTLE_MIN_MS = 200;      // let the last note ring before judging
static const uint16_t SETTLE_MAX_MS = 500;
static const uint16_t RESULT_IGNORE_MS = 1000;  // keys are ignored for the first second of the result
static const uint16_t RESULT_FLIP_MS = 1500;    // alternates the score with "NEW RECORD!"
static const uint16_t RECORD_FLIP_MS = 2000;    // Records alternates points and levels
static const uint16_t MESSAGE_MS = 1500;
static const uint16_t IDLE_AFTER_MS = 60000U;   // a minute with no input shows the idle screen
static const uint16_t IDLE_CHASE_MS = 400;      // speed of the idle LED chase
