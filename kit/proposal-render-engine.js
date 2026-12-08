// renderProposal's op on a Pyodide engine (#1949): the proposal written as an
// overlay, its components fetched, a layout box expanded (#1950), and the
// library's own render.py run over it by spec/tools/portrayal/proposal_render.py. Runs where the engine runs: in
// proposal-worker.js in a browser, on the caller's thread under Node.

/** Draw `files` at configuration `config` (null: the default) on `engine`,
 *  leaving out the layers `without` names (render.py's `--without`). */
export function renderOn(engine, files, config = null, without = []) {
  engine.renderOp ??= engine.serial(async (f, c, w) => {
    const { py } = engine;
    py.runPython('from portrayal import proposal_render');
    await engine.prepare(f, 'proposal_render.write');
    py.globals.set('_config_json', JSON.stringify(c ?? null));
    py.globals.set('_without_json', JSON.stringify(w ?? []));
    const out = JSON.parse(py.runPython(
      `json.dumps(proposal_render.render_written(_placed, ['${engine.lib}'], _root, json.loads(_config_json), _ex, json.loads(_without_json)))`));
    return { ...out, library: engine.library };
  });
  return engine.renderOp(files, config, without);
}
