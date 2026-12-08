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
  const review = {...REVIEW, passed: false, failures, shows: [{id: 'audit-ports', says: 'Every port, by name.'}], attempts: 3};
  const got = await reviewContent({review, files: FILES, render: renderer().render});
  assert.deepEqual(got, {stage: 'panel', passed: false, failures, attempts: 3,
    shows: [{id: 'audit-ports', says: 'Every port, by name.', undrawn: true}]});
});

// ---- the sources and facts stage (#1992) -----------------------------------------
const SOURCES_SHOWS = [
  {id: 'facts-table', says: 'The device and each fact with its document and page, and the gaps.'},
  {id: 'figure-alignment', says: 'The figure chosen for the front face, with its scale in millimetres and what it may be used for.'},
];
const SOURCES_REVIEW = {stage: 'sources', passed: true, failures: [], shows: SOURCES_SHOWS, attempts: 0};
// what build.sources() holds, as the staged build gives it
const held = (more = {}) => ({
  device: {vendor: 'example', name: 'sw-48', manufacturer: 'Example', model: 'SW-48', profile: 'networking', form: 'fixed',
    source: {document: 'sw-48.pdf', page: 1}},
  inLibrary: null,
  facts: [{fact: 'width', value: '440 mm', document: 'sw-48.pdf', page: 3, where: 'Table 2'},
    {fact: 'part-numbers', value: 'SW-48-AC', document: 'sw-48.pdf', page: 5}],
  gaps: [{fact: 'airflow', note: 'no document states a direction'}],
  figure: null, noFigure: null, unchecked: null, stops: [],
  ...more,
});
const never = async () => { throw new Error('a sources review draws no model'); };

test('a sources review shows each fact with its document and page, and the gaps apart from them', async () => {
  const got = await reviewContent({review: SOURCES_REVIEW, files: [], render: never, sources: held()});
  assert.deepEqual(got.shows[0], {id: 'facts-table', says: SOURCES_SHOWS[0].says,
    facts: [
      {name: 'Manufacturer', value: 'Example', source: 'sw-48.pdf, page 1'},
      {name: 'Model', value: 'SW-48', source: 'sw-48.pdf, page 1'},
      {name: 'In the library as', value: 'example/sw-48', source: null},
      {name: 'Width', value: '440 mm', source: 'sw-48.pdf, page 3, Table 2'},
      {name: 'Part numbers', value: 'SW-48-AC', source: 'sw-48.pdf, page 5'},
    ],
    gaps: [{name: 'Airflow', note: 'no document states a direction'}],
    stops: [], notices: []});
});

test('a sources review carries what the person is told and may carry on past', async () => {
  const notices = [{id: 'in-library', says: 'Example SW-48 is already in the library, as example/sw-48. The work can carry on, and the library\'s device is then used in place of this one.'}];
  const got = await reviewContent({review: SOURCES_REVIEW, files: [], render: never, sources: held({notices})});
  assert.deepEqual(got.shows[0].notices, [notices[0].says]);
  assert.deepEqual(got.shows[0].stops, []);
});

test('a sources review says first what stops the work', async () => {
  const stops = [{id: 'modular', says: 'Example SW-48 is a modular chassis. Add a device builds fixed devices only for now.'}];
  const got = await reviewContent({review: SOURCES_REVIEW, files: [], render: never, sources: held({stops})});
  assert.deepEqual(got.shows[0].stops, [stops[0].says]);
});

test('an aligned figure is shown in millimetres with the face outlined on it, and how it was proved', async () => {
  const u = figure();
  u.orthographic({box: [100, 50, 4500, 486], width: 440, height: 43.6});
  const fig = {document: 'sw-48.pdf', page: 2, figure: 'Figure 1', view: 'face-on', width: 4700, height: 700, dpi: 600,
    use: 'measure', status: u.status(), state: u.state()};
  const got = await reviewContent({review: SOURCES_REVIEW, files: [], render: never, sources: held({figure: fig}), href: 'fig.png'});
  const shown = got.shows[1];
  assert.equal(shown.figure, 'under');
  assert.equal(shown.note, null);
  assert.ok(shown.picture.startsWith('<svg xmlns="http://www.w3.org/2000/svg" class="stage-picture" data-frame="mm" viewBox="-10 -5 470 70">'), shown.picture.slice(0, 160));
  assert.ok(shown.picture.includes('<image href="fig.png" x="-10" y="-5" width="470" height="70"'));
  // the face the figure was checked against, where the model will be drawn
  assert.ok(shown.picture.includes('<rect class="face-outline" x="0" y="0" width="440" height="43.6"/>'), shown.picture.slice(-300));
  assert.deepEqual(shown.figures, [
    {name: 'Figure', value: 'sw-48.pdf, page 2, Figure 1'},
    {name: 'Scale', value: '10 pixels to the millimetre'},
    {name: 'Proved on', value: 'a known 43.6 mm, which measures 43.6 mm'},
    {name: 'Used for', value: 'measuring'},
  ]);
});

test('an angled figure is shown beside the work and marked for counting only', async () => {
  const u = createUnderlay({width: 4700, height: 700});
  const unchecked = 'Not checked against a drawing: the figure is angled, and it is seen from an angle, so it is used to count and order ports only and is never measured.';
  const fig = {document: 'sw-48.pdf', page: 2, view: 'angled', width: 4700, height: 700, dpi: 600, use: 'count', status: u.status(), state: u.state()};
  const got = await reviewContent({review: SOURCES_REVIEW, files: [], render: never, sources: held({figure: fig, unchecked}), href: 'fig.png'});
  const shown = got.shows[1];
  assert.deepEqual({figure: shown.figure, beside: shown.beside, note: shown.note, picture: shown.picture},
    {figure: 'beside', beside: {href: 'fig.png'}, note: unchecked, picture: undefined});
  assert.deepEqual(shown.figures, [{name: 'Figure', value: 'sw-48.pdf, page 2'}, {name: 'Used for', value: 'counting and ordering ports only'}]);
});

test('with no face-on figure the review says the face is not checked against a drawing', async () => {
  const unchecked = 'Not checked against a drawing: there is no face-on figure (only a three-quarter photograph).';
  const got = await reviewContent({review: SOURCES_REVIEW, files: [], render: never, sources: held({noFigure: 'only a three-quarter photograph', unchecked})});
  assert.deepEqual(got.shows[1], {id: 'figure-alignment', says: SOURCES_SHOWS[1].says, figure: 'none', note: unchecked, figures: []});
});

test('a panel review takes the figure and its mark from the sources stage', async () => {
  const unchecked = 'Not checked against a drawing: there is no face-on figure (none).';
  const none = await reviewContent({review: REVIEW, files: FILES, render: renderer().render, sources: held({noFigure: 'none', unchecked})});
  assert.deepEqual({figure: none.shows[0].figure, note: none.shows[0].note}, {figure: 'none', note: unchecked});
  const u = figure();
  u.orthographic({box: [100, 50, 4500, 486], width: 440, height: 43.6});
  const fig = {document: 'sw-48.pdf', page: 2, view: 'face-on', width: 4700, height: 700, use: 'measure', status: u.status(), state: u.state()};
  const under = await reviewContent({review: REVIEW, files: FILES, render: renderer().render, sources: held({figure: fig}), href: 'fig.png'});
  assert.equal(under.shows[0].figure, 'under');
  assert.ok(under.shows[0].picture.includes('<image href="fig.png" x="-10" y="-5"'));
});

// ---- the ears and kits stage, and the cutouts stage (#1994) -------------------------
const drawn = source => async () => ({device: 'sw-48', faces: {front: FACE}, dist: {'sw-48.source.json': JSON.stringify(source)}});

test('an ears review says how the ears are made, each position with the shipped one marked, and the kits', async () => {
  const shows = [{id: 'ears-and-kits', says: 'How the ears are made.'}, {id: 'ears-face', says: 'The front face as the ears leave it.'}];
  const source = {...SOURCE,
    chassis: {...SOURCE.chassis, ears: {h: 40, y: 1.8, positions: [{name: 'flush', at: 0, default: true},
      {name: 'mid', label: 'mid-mount', racks: ['2-post']}]}, kits: [{ref: 'cisco/nxk-acc-kit-1ru@1', supply: 'optional'}]},
    provenance: {...SOURCE.provenance, ears: {note: 'Separate ears. install guide page 12, Figure 4'}}};
  const got = await reviewContent({review: {...REVIEW, stage: 'ears', shows}, files: FILES, render: drawn(source)});
  assert.deepEqual(got.shows[0].figures, [
    {name: 'Ears', value: 'separate from the face, and not drawn on it'},
    {name: 'Span', value: '40 mm high, from 1.8 mm above the bottom of the chassis'},
    {name: 'Position', value: 'flush, 0 mm behind the faceplate, the position it ships in'},
    {name: 'Position', value: 'mid (mid-mount), 2-post racks only'},
    {name: 'Kit', value: 'cisco/nxk-acc-kit-1ru@1, optional'},
    {name: 'Source', value: 'Separate ears. install guide page 12, Figure 4'},
  ]);
  assert.equal(got.shows[1].picture, stagePicture({face: FACE}));
  // a plate as wide as the rack has its ears in the face; a device that is not racked has none to state
  const wide = await reviewContent({review: {...REVIEW, stage: 'ears', shows}, files: FILES,
    render: drawn({...SOURCE, chassis: {...SOURCE.chassis, width: 482.6}})});
  assert.deepEqual(wide.shows[0].figures, [{name: 'Ears', value: 'built into the face, which is drawn whole'},
    {name: 'Positions', value: 'none named'}, {name: 'Kits', value: 'none listed'}]);
  const wall = await reviewContent({review: {...REVIEW, stage: 'ears', shows}, files: FILES,
    render: drawn({...SOURCE, chassis: {width: 200, height: 100, depth: 50, mount: 'wall'}})});
  assert.deepEqual(wall.shows[0].figures, [{name: 'Ears', value: 'none: the device mounts as wall, and only a rack device has ears and kits'}]);
});

test('a cutouts review shows every opening over the underlay, counted and named with its place and size', async () => {
  const shows = [{id: 'cutouts-over-underlay', says: 'Every opening over the source underlay.'}, {id: 'cutouts-count', says: 'How many openings there are.'}];
  const source = {...SOURCE, views: {front: {size: {w: 440, h: 43.6}, panel: {cutouts: [
    {id: 'sys', at: [9.5, 31.5], size: [3, 3], shape: 'circle'}, {id: 'p1', at: [46, 12], size: [14.25, 10.4]}]}}}};
  const got = await reviewContent({review: {...REVIEW, stage: 'cutouts', shows}, files: FILES, render: drawn(source),
    underlay: {href: 'fig.png', status: figure().status()}});
  assert.equal(got.shows[0].figure, 'under');
  assert.equal(got.shows[0].picture, stagePicture({face: FACE, underlay: {href: 'fig.png', placement: PLACED}}));
  assert.deepEqual(got.shows[1].figures, [
    {name: 'Openings', value: '2'},
    {name: 'sys', value: 'circle, 3 x 3 mm, at 9.5, 31.5 mm'},
    {name: 'p1', value: 'rect, 14.25 x 10.4 mm, at 46, 12 mm'},
  ]);
  const none = await reviewContent({review: {...REVIEW, stage: 'cutouts', shows}, files: FILES, render: drawn(SOURCE)});
  assert.deepEqual(none.shows[1].figures, [{name: 'Openings', value: 'none: the face has no opening in it'}]);
});

test('the review of a reopened stage carries what the stages after it answered', async () => {
  const later = [{stage: 'ears', passed: true, failures: []},
    {stage: 'cutouts', passed: false, failures: [{check: 'cutouts-on-face', rule: 'L150', message: 'front: cutout p3 lies outside the face'}]}];
  const got = await reviewContent({review: {...REVIEW, later}, files: FILES, render: renderer().render});
  assert.deepEqual(got.later, later);
  assert.equal((await reviewContent({review: REVIEW, files: FILES, render: renderer().render})).later, undefined);
});

// ---- the silkscreen and the components (#1995) ----------------------------------
// a render stand-in that keeps what it was asked, to see the printing is drawn
const asking = source => {
  const asked = [];
  return {asked, render: async (files, options) => {
    asked.push(options);
    return {device: 'sw-48', faces: {front: FACE}, dist: {'sw-48.source.json': JSON.stringify(source)}};
  }};
};

test('a silkscreen review shows the face with its printing, and each legend and mark with what it belongs to', async () => {
  const shows = [{id: 'legends-over-underlay', says: 'The front face with its printing.'}, {id: 'legends-list', says: 'Each legend and mark.'}];
  const source = {...SOURCE, views: {front: {size: {w: 440, h: 43.6}, silkscreen: [
    {id: 'n1', at: [53.1, 26.5], text: '1', 'font-size': 2, for: 'p1'},
    {id: 'leader', at: [60, 27], path: 'M 0 0 H 15', for: ['p1', 'p2']},
    {at: [420, 8], text: 'SW-48', rotate: -90, for: 'chassis'}]}}};
  const r = asking(source);
  const got = await reviewContent({review: {...REVIEW, stage: 'silkscreen', shows}, files: FILES, render: r.render,
    underlay: {href: 'fig.png', status: figure().status()}});
  // the printing is what this review is about, so it is not left out, and the face is drawn once
  assert.deepEqual(r.asked, [{}]);
  assert.equal(got.shows[0].figure, 'under');
  assert.deepEqual(got.shows[1].figures, [
    {name: 'Legends and marks', value: '3'},
    {name: 'n1', value: '"1", 2 mm type, at 53.1, 26.5 mm, for p1'},
    {name: 'leader', value: 'a line or symbol, at 60, 27 mm, for p1 and p2'},
    {name: 'SW-48', value: '"SW-48", turned -90 degrees, at 420, 8 mm, for the whole unit'},
  ]);
  const none = await reviewContent({review: {...REVIEW, stage: 'silkscreen', shows}, files: FILES, render: drawn(SOURCE)});
  assert.deepEqual(none.shows[1].figures, [{name: 'Legends and marks', value: 'none: nothing is printed on the face'}]);
});

test('a components review lists each part with its group and number, and each shared candidate with its marks', async () => {
  const shows = [{id: 'components-over-underlay', says: 'The front face with every part.'}, {id: 'components-list', says: 'Each part.'}];
  const source = {...SOURCE, groups: {sfp: {term: 'Port', role: 'traffic', 'index-origin': 1}},
    views: {front: {size: {w: 440, h: 43.6}, components: {placements: [
      {ref: 'std/sfp@1', id: 'p1', at: [46, 12.2], group: 'sfp', 'rel-pos': 1},
      {ref: 'example/osfp-xd@1', id: 'p3', at: [74.5, 12.2], rotate: 180}]}}}};
  const candidates = [{ref: 'example/osfp-xd@1', for: 'osfp-xd', newStandard: true, marks: ['shared candidate', 'new standard needed'], built: true}];
  const notices = [{id: 'shared-candidate', says: 'A shared candidate may be redrawn.'}];
  const r = asking(source);
  const got = await reviewContent({review: {...REVIEW, stage: 'components', shows, candidates, notices}, files: FILES, render: r.render});
  assert.deepEqual(r.asked, [{}]);
  assert.deepEqual(got.shows[1].figures, [
    {name: 'Parts', value: '2'},
    {name: 'Group sfp', value: 'Port, traffic, numbered from 1'},
    {name: 'p1', value: 'std/sfp@1, Port 1 of sfp, at 46, 12.2 mm'},
    {name: 'p3', value: 'example/osfp-xd@1, in no group, turned 180 degrees, at 74.5, 12.2 mm'},
    {name: 'Shared candidate', value: 'example/osfp-xd@1, in place of osfp-xd: shared candidate, new standard needed'},
  ]);
  // what the person is told once about a shared candidate travels with the review
  assert.deepEqual(got.notices, notices);
  assert.deepEqual(got.candidates, candidates);
});
