// Injected by the HRFlow desktop host (not part of Astra's frontend files). It opens the QWebChannel,
// wraps the backend's read/act in promises, relays backend events, and attaches the adapter once.
(function () {
  'use strict';
  if (typeof QWebChannel !== 'function' || !window.qt || !qt.webChannelTransport) return;
  const TERMINAL = ['completed', 'failed', 'cancelled'];
  const ENDED_MAX = 200; // finished jobs remembered for late waiters (a cancel's answer, a slow act reply)
  new QWebChannel(qt.webChannelTransport, function (channel) {
    const backend = channel.objects.hrflow;
    const listeners = new Set();
    const call = (method, request) => new Promise((resolve, reject) => {
      backend[method](JSON.stringify(request), (text) => {
        let answer;
        try { answer = JSON.parse(text); } catch (_) { reject(new Error('Invalid backend response')); return; }
        if (answer.ok) { resolve(answer.value); return; }
        const err = new Error(answer.error.message);
        Object.assign(err, answer.error);
        reject(err);
      });
    });
    backend.event.connect((text) => {
      let event;
      try { event = JSON.parse(text); } catch (_) { return; }
      listeners.forEach((fn) => { try { fn(event); } catch (_) { /* a listener must not break others */ } });
    });
    // A job (file load, tool run, export, …) is accepted at once and finishes later. Every act that names a
    // job waits for that job's terminal event: the original action and a cancel request can both wait on the
    // same job, and a job that ended before its waiter arrived is still delivered from a bounded memory.
    const waiters = new Map(); // job id -> [settle, …]
    const ended = new Map(); // job id -> terminal job, oldest first
    const remember = (job) => {
      ended.delete(job.id);
      ended.set(job.id, job);
      while (ended.size > ENDED_MAX) ended.delete(ended.keys().next().value);
    };
    listeners.add((e) => {
      if (e.type !== 'job' || !TERMINAL.includes(e.job.state)) return;
      remember(e.job);
      const list = waiters.get(e.job.id);
      if (!list) return;
      waiters.delete(e.job.id);
      list.forEach((settle) => settle(e.job));
    });
    const act = (request) => call('act', request).then((value) => {
      const job = value && value.job;
      if (!job) return value;
      return new Promise((resolve, reject) => {
        const settle = (end) => {
          if (end.state === 'completed') { resolve(Object.assign({}, value, { job: end })); return; }
          const err = new Error(end.error ? end.error.message : end.state);
          Object.assign(err, end.error || {}, { code: end.error ? end.error.code : end.state, job: end });
          reject(err);
        };
        if (TERMINAL.includes(job.state)) { remember(job); settle(job); return; }
        if (ended.has(job.id)) { settle(ended.get(job.id)); return; }
        const list = waiters.get(job.id) || [];
        list.push(settle);
        waiters.set(job.id, list);
      });
    });
    const adapter = Object.freeze({
      version: 1,
      contract: '1.2', // the wire level the delivered frontend checks; unchanged
      contractRevision: '1.3', // additions since 1.2, all backward compatible (see FRONTEND_CONTRACT.md §0)
      read: (request) => call('read', request),
      act,
      subscribe: (fn) => { listeners.add(fn); return () => listeners.delete(fn); },
    });
    const attach = () => {
      if (typeof window.attachHRFlow === 'function') window.attachHRFlow(adapter);
      else setTimeout(attach, 20);
    };
    attach();
  });
})();
