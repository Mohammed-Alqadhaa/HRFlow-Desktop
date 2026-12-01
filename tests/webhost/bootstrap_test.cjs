// Drives the real src/hrflow/webhost/bootstrap.js with a fake QWebChannel (run by test_bootstrap.py).
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const source = fs.readFileSync(path.join(__dirname, '..', '..', 'src', 'hrflow', 'webhost', 'bootstrap.js'), 'utf8');

function host() {
  // the backend side: act answers are queued by the test; events are emitted by hand
  const eventFns = [];
  const answers = [];
  const backend = {
    read: (text, cb) => setTimeout(() => cb(JSON.stringify({ ok: true, value: { echo: JSON.parse(text) } })), 0),
    act: (text, cb) => {
      const next = answers.shift();
      setTimeout(() => cb(JSON.stringify(next)), next && next.delay ? next.delay : 0);
    },
    event: { connect: (fn) => eventFns.push(fn) },
  };
  const ctx = {
    window: {}, setTimeout, clearTimeout, console, JSON, Promise, Map, Set, Object, Error,
    qt: { webChannelTransport: {} },
    QWebChannel: function (_transport, ready) { ready({ objects: { hrflow: backend } }); },
  };
  ctx.window.qt = ctx.qt;
  let adapter = null;
  ctx.window.attachHRFlow = (a) => { adapter = a; };
  vm.createContext(ctx);
  vm.runInContext(source, ctx);
  return {
    adapter: () => adapter,
    answer: (value, delay) => answers.push({ ok: true, value, delay }),
    refuse: (error) => answers.push({ ok: false, error }),
    emit: (event) => eventFns.forEach((fn) => fn(JSON.stringify(event))),
  };
}

const job = (id, state, extra) => Object.assign({ id, operation: 'runTool', state, cancellable: true,
  scope: 'tools:payroll', route: 'tools', tool: 'payroll' }, extra || {});
const tick = (ms) => new Promise((r) => setTimeout(r, ms || 5));

async function main() {
  const results = {};

  // 1. the adapter: wire level unchanged, revision announced
  {
    const h = host(); await tick();
    const a = h.adapter();
    assert.strictEqual(a.version, 1);
    assert.strictEqual(a.contract, '1.2');
    assert.strictEqual(a.contractRevision, '1.3');
    assert.ok(Object.isFrozen(a));
    results.adapter = 'ok';
  }

  // 2. two waiters on one job: the original action and a cancel request both settle on its terminal event
  {
    const h = host(); await tick();
    const a = h.adapter();
    h.answer({ accepted: true, job: job('job-1', 'running') });
    const original = a.act({ operation: 'runTool' });
    await tick();
    h.answer({ accepted: true, job: job('job-1', 'running') });
    const cancel = a.act({ operation: 'cancelJob' });
    await tick();
    h.emit({ type: 'job', job: job('job-1', 'cancelled') });
    const outcomes = await Promise.allSettled([original, cancel]);
    assert.deepStrictEqual(outcomes.map((o) => o.status), ['rejected', 'rejected']);
    assert.ok(outcomes.every((o) => o.reason.code === 'cancelled'));
    results.two_waiters = 'ok';
  }

  // 3. the job ended before its waiter arrived (late act reply): delivered from memory
  {
    const h = host(); await tick();
    const a = h.adapter();
    h.answer({ accepted: true, job: job('job-2', 'running') }, 30); // slow reply
    const p = a.act({ operation: 'runTool' });
    await tick(5);
    h.emit({ type: 'job', job: job('job-2', 'completed') });
    const v = await p;
    assert.strictEqual(v.job.state, 'completed');
    results.late_reply = 'ok';
  }

  // 4. a job started by a read (no waiter) is remembered; a later act naming it settles at once
  {
    const h = host(); await tick();
    const a = h.adapter();
    h.emit({ type: 'job', job: job('job-3', 'completed', { operation: 'loadSources', scope: 'compare', route: 'compare', tool: null }) });
    h.answer({ accepted: true, job: job('job-3', 'running') });
    const v = await a.act({ operation: 'cancelJob' });
    assert.strictEqual(v.job.state, 'completed');
    results.read_started = 'ok';
  }

  // 5. failure carries the engine's code and message; an act without a job resolves at once
  {
    const h = host(); await tick();
    const a = h.adapter();
    h.answer({ accepted: true, job: job('job-4', 'running') });
    const p = a.act({ operation: 'runTool' });
    await tick();
    h.emit({ type: 'job', job: job('job-4', 'failed', { error: { code: 'engine_error', message: 'Columns not confirmed' } }) });
    await assert.rejects(p, (e) => e.code === 'engine_error' && e.message === 'Columns not confirmed');
    h.answer({ accepted: true, revision: 'r' });
    assert.strictEqual((await a.act({ operation: 'mapColumns' })).revision, 'r');
    h.refuse({ code: 'stale_revision', message: 'Read again', retryable: true });
    await assert.rejects(a.act({ operation: 'mapColumns' }), (e) => e.code === 'stale_revision' && e.retryable);
    results.errors = 'ok';
  }

  // 6. a late cancel after the export file was written completes (lateCancel), not "cancelled"
  {
    const h = host(); await tick();
    const a = h.adapter();
    h.answer({ accepted: true, job: job('job-5', 'running', { operation: 'exportFile' }) });
    const p = a.act({ operation: 'exportFile' });
    await tick();
    h.emit({ type: 'job', job: job('job-5', 'completed', { operation: 'exportFile', lateCancel: true }) });
    const v = await p;
    assert.strictEqual(v.job.lateCancel, true);
    results.late_cancel = 'ok';
  }

  // 7. the memory of finished jobs is bounded (oldest forgotten)
  {
    const h = host(); await tick();
    const a = h.adapter();
    for (let i = 0; i < 205; i++) h.emit({ type: 'job', job: job('old-' + i, 'completed') });
    h.answer({ accepted: true, job: job('old-0', 'running') });
    const forgotten = a.act({ operation: 'cancelJob' });
    let settled = false;
    forgotten.then(() => { settled = true; }, () => { settled = true; });
    await tick(20);
    assert.strictEqual(settled, false); // old-0 was evicted: the act waits for a new terminal event
    h.emit({ type: 'job', job: job('old-0', 'cancelled') });
    await assert.rejects(forgotten, (e) => e.code === 'cancelled');
    h.answer({ accepted: true, job: job('old-204', 'running') });
    assert.strictEqual((await a.act({ operation: 'cancelJob' })).job.state, 'completed'); // still remembered
    results.bounded = 'ok';
  }

  // 8. a listener that throws does not stop the others or the waiters
  {
    const h = host(); await tick();
    const a = h.adapter();
    const seen = [];
    a.subscribe(() => { throw new Error('bad listener'); });
    const off = a.subscribe((e) => seen.push(e.job.id));
    h.answer({ accepted: true, job: job('job-6', 'running') });
    const p = a.act({ operation: 'runTool' });
    await tick();
    h.emit({ type: 'job', job: job('job-6', 'completed') });
    await p;
    off();
    h.emit({ type: 'job', job: job('job-7', 'completed') });
    assert.deepStrictEqual(seen, ['job-6']);
    results.listeners = 'ok';
  }

  console.log(JSON.stringify(results));
}

main().catch((e) => { console.error(e && e.stack ? e.stack : e); process.exit(1); });
