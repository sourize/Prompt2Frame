import assert from "node:assert/strict";
import { test } from "node:test";
import { clock, fileName, timeIn, wordAt } from "../src/timing.ts";

const beats = [0, 0.5, 2, 2, 3];

test("time finds its word", () => {
  assert.deepEqual([-1, 0, 0.6, 2, 9].map((t) => wordAt(beats, t)), [-1, 0, 1, 3, 4]);
  assert.equal(wordAt([], 1), -1);
});

test("a word finds its time, inside the film", () => {
  assert.equal(timeIn(beats, 4, 1, 0), 0.5);
  assert.equal(timeIn(beats, 4, 1, 0.5), 1.25);
  assert.equal(timeIn(beats, 4, 4, 2), 3.95);
  assert.equal(timeIn([], 4, 0, -1), 0);
});

test("labels", () => {
  assert.deepEqual([0.2, 90, 125, 80000].map(clock), ["1 second", "90 seconds", "3 minutes", "22 hours"]);
  assert.equal(fileName('Write "hello, wörld"!'), "write-hello-w-rld.mp4");
  assert.equal(fileName("你好"), "film.mp4");
});
