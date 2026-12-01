// What a Node driver prints for a call that threw: the message and the stack
// for an Error, and every own field of anything else, so a rejection that is
// not an Error (a Pyodide or worker object) never prints as "[object Object]".
export function describeError(e) {
  if (e instanceof Error) return String(e.stack || `${e.name}: ${e.message}`);
  if (e && typeof e === 'object') {
    try {
      return `${Object.prototype.toString.call(e)} ${JSON.stringify(e, Object.getOwnPropertyNames(e))}`;
    } catch {
      return Object.prototype.toString.call(e);
    }
  }
  return String(e);
}
