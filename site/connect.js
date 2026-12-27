/** Questions to a worker and their answers: ask(what, args) -> a promise. hear(what, value): what it tells on its own while it works */
export function connect(worker, hear = () => {}) {
  const wait = new Map();
  let n = 0;
  worker.onmessage = ({ data: d }) => {
    if (d.tell) return hear(d.tell, d.value);
    const w = wait.get(d.id);
    wait.delete(d.id);
    'error' in d ? w[1](new Error(d.error)) : w[0](d.ok);
  };
  worker.onerror = e => { for (const [, no] of wait.values()) no(new Error(e.message || 'the worker did not load')); wait.clear(); };
  return (what, args, move = []) => new Promise((ok, no) => { wait.set(++n, [ok, no]); worker.postMessage({ id: n, do: what, args }, move); });
}
