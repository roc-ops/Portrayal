// The facts both the Add a device page and a checkout take from the kit, so
// neither retypes them (spec #1984, ADR 0004): how a citation is worded, when
// the library already holds a device, and the rules every connection gives its
// AI. Node's own tests; spec/tests/test_proposal_kit_facts.py runs them.
import test from 'node:test';
import assert from 'node:assert/strict';
import * as kit from '../../../kit/proposal.js';
import { checkoutHost, checkoutStages, libraryDevices } from '../../tools/stage.mjs';

const DEVICES = [
  { ns: 'edgecore', name: 'as7726-32x', manufacturer: 'Edgecore', model: 'AS7726-32X' },
  { ns: 'example', name: 'sw-48', manufacturer: 'Example Networks', model: 'SW-48' },
];

test('a citation reads document, page, then the place on the page', () => {
  assert.equal(kit.citedAt({ document: 'sheet.pdf', page: 3 }), 'sheet.pdf, page 3');
  assert.equal(kit.citedAt({ document: 'sheet.pdf', page: 3, where: 'table 2' }), 'sheet.pdf, page 3, table 2');
  // a page that marks a file name up names it its own way
  assert.equal(kit.citedAt({ document: 'sheet.pdf', page: 3, where: 'table 2' }, d => `\`${d}\``), '`sheet.pdf`, page 3, table 2');
});

test('the library holds a device by its folder, or by its maker and model under any folder', () => {
  const ask = { vendor: 'edgecore', name: 'as7726-32x', manufacturer: 'Edgecore', model: 'AS7726-32X' };
  assert.deepEqual(kit.knownDevice(DEVICES, ask), { ref: 'edgecore/as7726-32x' });
  // the agent chose another folder name for the same product
  assert.deepEqual(kit.knownDevice(DEVICES, { ...ask, vendor: 'accton', name: 'as7726' }), { ref: 'edgecore/as7726-32x' });
  // case and outer spaces are not a different product
  assert.deepEqual(kit.knownDevice(DEVICES, { vendor: 'x', name: 'y', manufacturer: ' edgecore ', model: 'as7726-32x' }), { ref: 'edgecore/as7726-32x' });
  assert.equal(kit.knownDevice(DEVICES, { vendor: 'x', name: 'y', manufacturer: 'Edgecore', model: 'AS9999' }), null);
  // a device with no maker or model stated matches no device with none
  assert.equal(kit.knownDevice([{ ns: 'a', name: 'b' }], { vendor: 'x', name: 'y' }), null);
});

test('a checkout answers the same question the same way, from the device files', async () => {
  const devices = libraryDevices();
  assert.ok(devices.length > 500, `the checkout lists its devices, got ${devices.length}`);
  const held = devices.find(d => d.ns === 'edgecore' && d.name === 'as7726-32x');
  assert.deepEqual(held, { ns: 'edgecore', name: 'as7726-32x', manufacturer: 'Edgecore', model: 'AS7726-32X' });
  // a quoted scalar is read as its value
  assert.ok(devices.every(d => !/^['"]/.test(d.model ?? '')), 'no model keeps its quote marks');
  const { known } = checkoutHost();
  assert.deepEqual(await known({ vendor: 'edgecore', name: 'as7726-32x', manufacturer: 'Edgecore', model: 'AS7726-32X' }), { ref: 'edgecore/as7726-32x' });
  // the page's answer for a folder the agent named differently, and now the checkout's too
  assert.deepEqual(await known({ vendor: 'accton', name: 'as7726', manufacturer: 'edgecore', model: 'as7726-32x' }), { ref: 'edgecore/as7726-32x' });
  assert.equal(await known({ vendor: 'example', name: 'sw-48', manufacturer: 'Example Networks', model: 'SW-48' }), null);
});

test('the rules every connection gives its AI come with the stage definitions', () => {
  const stages = checkoutStages();
  const framing = kit.agentRules(stages);
  assert.deepEqual(framing.rules.map(r => r.id), ['sizes', 'answer']);
  assert.match(framing.rules[0].says, /never/i);
  assert.match(framing.rules[1].says, /page/);
  // a stage that builds the rear brings the rear's sentence; no other stage does
  const by = id => stages.stages.find(s => s.id === id);
  assert.match(kit.agentRules(stages, by('rear-cutouts')).rear, /rear's own figure|figure of the rear/);
  assert.equal(kit.agentRules(stages, by('cutouts')).rear, '');
  assert.equal(kit.agentRules(stages, by('audit')).rear, '');
  assert.equal(kit.agentRules(stages, null).rear, '');
  // a stages document with no rules is one an older build wrote: said, not guessed round
  assert.throws(() => kit.agentRules({ stages: [] }), /agent/);
});
