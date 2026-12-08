// WHAT A STAGE REVIEW SHOWS (#1993, spec #1984): the model over the source
// underlay, and the stage's figures. The Add a device page and the checkout's
// local review page both get it from `reviewContent`, so they show one picture.
// Run by spec/tests/test_proposal_review.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import {stagePicture, reviewContent, createUnderlay} from '../../../kit/proposal.js';

const FACE = '<?xml version="1.0" encoding="UTF-8"?>\n'
  + '<svg xmlns="http://www.w3.org/2000/svg" width="440mm" height="52.32mm" viewBox="0 -8.72 440 52.32" data-view="front">'
  + '<rect id="chassis-faceplate" x="0" y="0" width="440" height="43.6"/></svg>\n';
const PLACED = {x: -10, y: -5, width: 470, height: 70, mmPerPx: 0.1};

test('the stage picture is the model over the figure, both in the model\'s millimetres', () => {
  const svg = stagePicture({face: FACE, underlay: {href: 'fig.png', placement: PLACED}});
  // the box holds the whole figure and the whole face, band included
  assert.ok(svg.startsWith('<svg xmlns="http://www.w3.org/2000/svg" class="stage-picture" data-frame="mm" viewBox="-10 -8.72 470 73.72">'), svg.slice(0, 160));
  const under = svg.indexOf('<g class="source-underlay"><image href="fig.png" x="-10" y="-5" width="470" height="70"');
  const model = svg.indexOf('<g class="stage-model"><svg xmlns="http://www.w3.org/2000/svg" x="0" y="-8.72" width="440" height="52.32" viewBox="0 -8.72 440 52.32" data-view="front">');
  assert.ok(under > 0 && model > under, svg);
  assert.ok(svg.includes('<rect id="chassis-faceplate" x="0" y="0" width="440" height="43.6"/></svg></g></svg>'));
  assert.ok(!svg.includes('<?xml') && !svg.includes('440mm'));
});

test('with no underlay the stage picture is the model alone, in its own box', () => {
  const svg = stagePicture({face: FACE});
  assert.ok(svg.startsWith('<svg xmlns="http://www.w3.org/2000/svg" class="stage-picture" data-frame="mm" viewBox="0 -8.72 440 52.32"><g class="stage-model">'), svg.slice(0, 200));
  assert.ok(!svg.includes('source-underlay'));
  assert.throws(() => stagePicture({face: '<p>not a drawing</p>'}), /not an SVG with a viewBox/);
});

// ---- what the review of a stage shows ------------------------------------------
const SHOWS = [
  {id: 'panel-over-underlay', says: 'The bare panel over the source underlay, with silkscreen left out.'},
  {id: 'panel-figures', says: 'The chassis width, height and depth, the rack units and the source they come from.'},
];
const REVIEW = {stage: 'panel', passed: true, failures: [], shows: SHOWS, attempts: 0};
const FILES = [{box: 'device', path: 'example/sw-48/device.yaml', text: 'name: sw-48\n'}];
const SOURCE = {name: 'sw-48', chassis: {width: 440, height: 43.6, depth: 300, ru: 1},
  provenance: {chassis: {confidence: 'datasheet', note: 'datasheet page 3, the dimensions row'}}};
// stands in for renderProposal: the library's drawing is not what is tested here
const renderer = () => {
  const asked = [];
  const render = async (files, options) => {
    asked.push({files, options});
    return {device: 'sw-48', faces: {front: FACE}, dist: {'sw-48.source.json': JSON.stringify(SOURCE)}};
  };
  return {asked, render};
};
// a 440 x 43.6 mm panel at 10 px/mm, its corner at pixel (100, 50)
const figure = () => {
  const u = createUnderlay({width: 4700, height: 700});
  u.setScale({fit: [{a: {x: 100, y: 50}, b: {x: 4500, y: 50}, mm: 440}], proof: {a: {x: 100, y: 50}, b: {x: 100, y: 486}, mm: 43.6}});
  u.setOrigin({x: 100, y: 50});
  return u;
};

test('a panel review shows the panel over the proved underlay with silkscreen left out, and its figures', async () => {
  const {asked, render} = renderer();
  const got = await reviewContent({review: REVIEW, files: FILES, render, underlay: {href: 'fig.png', status: figure().status()}});
  assert.deepEqual(asked, [{files: FILES, options: {without: ['silkscreen']}}]);
  assert.deepEqual({stage: got.stage, passed: got.passed, failures: got.failures}, {stage: 'panel', passed: true, failures: []});
  const [picture, figures] = got.shows;
  assert.deepEqual({id: picture.id, says: picture.says, figure: picture.figure, note: picture.note},
    {id: 'panel-over-underlay', says: SHOWS[0].says, figure: 'under', note: null});
  assert.equal(picture.picture, stagePicture({face: FACE, underlay: {href: 'fig.png', placement: {x: -10, y: -5, width: 470, height: 70, mmPerPx: 0.1}}}));
  assert.deepEqual(figures, {id: 'panel-figures', says: SHOWS[1].says, figures: [
    {name: 'Width', value: '440 mm'}, {name: 'Height', value: '43.6 mm'}, {name: 'Depth', value: '300 mm'},
    {name: 'Rack units', value: '1'}, {name: 'Mount', value: 'rack'},
    {name: 'Source', value: 'datasheet page 3, the dimensions row (datasheet)'}]});
});

test('a figure that may not be measured is shown beside the model, never under it, with the reason', async () => {
  const angled = figure();
  angled.orthographic({box: [100, 50, 4500, 600], width: 440, height: 43.6});
  const got = await reviewContent({review: REVIEW, files: FILES, render: renderer().render, underlay: {href: 'fig.png', status: angled.status()}});
  const [picture] = got.shows;
  assert.equal(picture.figure, 'beside');
  assert.equal(picture.picture, stagePicture({face: FACE}));
  assert.deepEqual(picture.beside, {href: 'fig.png'});
  assert.match(picture.note, /^Not checked against a drawing: this figure can only be counted on, not measured/);
});

test('with no figure at all the model is shown alone and marked not checked against a drawing', async () => {
  const got = await reviewContent({review: REVIEW, files: FILES, render: renderer().render});
  assert.equal(got.shows[0].figure, 'none');
  assert.equal(got.shows[0].note, 'Not checked against a drawing: no source underlay was given.');
  assert.equal(got.shows[0].picture, stagePicture({face: FACE}));
});

test('a review whose checks failed lists the failures, and a thing no one draws yet says so', async () => {
  const failures = [{check: 'panel-lint', says: 'x', rule: 'L125', severity: 'warning', line: null, message: 'a rack device states `ru`.'}];
  const review = {...REVIEW, passed: false, failures, shows: [{id: 'cutouts-count', says: 'Every cutout, counted.'}], attempts: 3};
  const got = await reviewContent({review, files: FILES, render: renderer().render});
  assert.deepEqual(got, {stage: 'panel', passed: false, failures, attempts: 3,
    shows: [{id: 'cutouts-count', says: 'Every cutout, counted.', undrawn: true}]});
});
