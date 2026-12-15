#!/usr/bin/env node
"use strict";

// Headless driver for the Pony IDE emulator.
// Loads lua_emulator.js and stormworks_lua_api.js from SWBUILD_LUA_EDITOR
// (or --editor). Does not copy that project. The game itself is not started.

const fs = require("fs");
const path = require("path");
const vm = require("vm");

const stderr = process.stderr.write.bind(process.stderr);
console.log = (...args) => stderr(args.map(String).join(" ") + "\n");
console.info = console.log;
console.debug = console.log;
console.error = console.log;

function usage() {
  return (
    "usage: node tools/pony_lua_host.js --editor DIR --script FILE " +
    "[--ticks N] [--number CH=VAL] [--bool CH=true|false]"
  );
}

function parseArgs(argv) {
  const out = { ticks: 1, numbers: {}, bools: {} };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "--editor") {
      out.editor = argv[++i];
    } else if (arg === "--script") {
      out.script = argv[++i];
    } else if (arg === "--ticks") {
      out.ticks = Number(argv[++i]);
    } else if (arg === "--number") {
      const [channel, value] = argv[++i].split("=");
      out.numbers[Number(channel)] = Number(value);
    } else if (arg === "--bool") {
      const [channel, value] = argv[++i].split("=");
      out.bools[Number(channel)] = value === "true";
    } else {
      throw new Error(usage());
    }
  }
  if (!out.editor || !out.script) {
    throw new Error(usage());
  }
  if (!Number.isInteger(out.ticks) || out.ticks < 1) {
    throw new Error("--ticks must be a positive integer");
  }
  return out;
}

function sink() {
  return 0;
}

function installStubs() {
  const prints = [];
  const outputs = { bool: {}, number: {} };
  const inputs = { bool: {}, number: {} };
  const ready = [];

  global.LOADER = {
    EVENT: {
      PAGE_READY: "Page Loaded",
      LUA_EMULATOR_READY: "Lua Emulator",
      STORMWORKS_LUA_API_READY: "Stormworks Lua API",
    },
    on(event, callback) {
      if (event === "Page Loaded") {
        ready.push(callback);
      }
    },
    done() {},
  };
  global.CONSOLE = {
    COLOR: { ERROR: "error", WARNING: "warning", DEBUG: "debug", SPECIAL: "special" },
    print(text, color) {
      prints.push({ text: String(text), color: color || null });
    },
    setPrintColor() {},
    reset() {},
    notifiyTickOrDrawOver() {},
  };
  global.ENGINE = {
    pauseScript() {},
    errorStop() {
      global.__ponyErrorStop = true;
    },
    notifyInfiniteLoopDetected() {
      global.__ponyInfinite = true;
    },
  };
  global.EDITORS = {
    getActiveEditor() {
      return { markError() {} };
    },
  };
  global.HttpLocalhost = { get() {} };
  global.INPUT = {
    getBoolValue(channel) {
      return inputs.bool[channel] === true;
    },
    getNumberValue(channel) {
      const value = inputs.number[channel];
      return typeof value === "number" ? value : 0;
    },
    setBool(channel, value) {
      inputs.bool[channel] = value;
    },
    setNumber(channel, value) {
      inputs.number[channel] = value;
    },
    reset() {},
  };
  global.OUTPUT = {
    setBool(channel, value) {
      outputs.bool[String(channel)] = value === true;
    },
    setNumber(channel, value) {
      outputs.number[String(channel)] = value;
    },
    reset() {
      outputs.bool = {};
      outputs.number = {};
    },
    refresh() {},
  };
  global.PROPERTY = {
    getBool() {
      return null;
    },
    getNumber() {
      return null;
    },
    getText() {
      return null;
    },
  };
  global.CANVAS = {
    width: () => 32,
    height: () => 32,
    reset() {},
    resetTouchpoints() {},
  };
  global.PAINT = new Proxy({}, { get: () => sink });
  global.MAP = new Proxy({}, { get: () => sink });
  const chain = {
    on() {
      return chain;
    },
    html() {
      return chain;
    },
    text() {
      return chain;
    },
    prop() {
      return chain;
    },
    append() {
      return chain;
    },
    find() {
      return chain;
    },
    val() {
      return "";
    },
    addClass() {
      return chain;
    },
    removeClass() {
      return chain;
    },
  };
  global.jQuery = () => chain;
  global.$ = global.jQuery;
  return { prints, outputs, inputs, ready };
}

function finish(payload) {
  process.stdout.write(JSON.stringify(payload) + "\n");
  process.exit(0);
}

function main() {
  let args;
  try {
    args = parseArgs(process.argv.slice(2));
  } catch (err) {
    finish({ ok: false, error: String(err.message || err), prints: [], output: null, ticks: 0 });
    return;
  }
  const editor = path.resolve(args.editor);
  const fengariPath = path.join(editor, "scripts", "lib", "fengari_web.js");
  const emulatorPath = path.join(editor, "src", "scripts", "lua_emulator.js");
  const apiPath = path.join(editor, "src", "scripts", "stormworks_lua_api.js");
  for (const file of [fengariPath, emulatorPath, apiPath]) {
    if (!fs.existsSync(file)) {
      finish({
        ok: false,
        error: "missing emulator file " + file,
        prints: [],
        output: null,
        ticks: 0,
      });
      return;
    }
  }
  global.window = global;
  global.fengari = require(fengariPath);
  const stubs = installStubs();
  for (const [channel, value] of Object.entries(args.numbers)) {
    stubs.inputs.number[Number(channel)] = value;
  }
  for (const [channel, value] of Object.entries(args.bools)) {
    stubs.inputs.bool[Number(channel)] = value;
  }
  try {
    vm.runInThisContext(fs.readFileSync(emulatorPath, "utf8"), { filename: emulatorPath });
    vm.runInThisContext(fs.readFileSync(apiPath, "utf8"), { filename: apiPath });
    for (const callback of stubs.ready) {
      callback();
    }
    const source = fs.readFileSync(args.script, "utf8");
    const loaded = global.fengari.load(source, null, global.LUA_EMULATOR.l());
    loaded();
    for (let tick = 0; tick < args.ticks; tick += 1) {
      global.LUA_EMULATOR.tick();
      global.LUA_EMULATOR.draw();
    }
  } catch (err) {
    const message = err && err.message ? String(err.message) : String(err);
    finish({
      ok: false,
      error: message,
      prints: stubs.prints,
      output: stubs.outputs,
      ticks: args.ticks,
      infinite: global.__ponyInfinite === true,
    });
    return;
  }
  const errorPrint = stubs.prints.find((item) => item.color === "error");
  const failed = global.__ponyErrorStop === true || errorPrint !== undefined;
  finish({
    ok: !failed,
    error: failed ? (errorPrint ? errorPrint.text : "emulator stopped") : null,
    prints: stubs.prints,
    output: stubs.outputs,
    ticks: args.ticks,
    infinite: global.__ponyInfinite === true,
  });
}

main();
