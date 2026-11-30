// Injected by the HRFlow desktop host (not part of Astra's frontend files). It opens the QWebChannel,
// wraps the backend's read/act in promises, relays backend events, and attaches the adapter once.
(function () {
  'use strict';
  if (typeof QWebChannel !== 'function' || !window.qt || !qt.webChannelTransport) return;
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
    // A job (file load, tool run, export) is accepted at once and finishes later: act resolves only when
    // the job really completed, and rejects with the engine's message when it failed or was cancelled.
    const terminal = new Map();
    const ended = new Map(); // a job that finished before its waiter was registered
    listeners.add((e) => {
      if (e.type !== 'job' || !['completed', 'failed', 'cancelled'].includes(e.job.state)) return;
      const waiter = terminal.get(e.job.id);
      if (waiter) { terminal.delete(e.job.id); waiter(e.job); } else ended.set(e.job.id, e.job);
    });
    const act = (request) => call('act', request).then((value) => {
      const job = value && value.job;
      if (!job || ['completed', 'failed', 'cancelled'].includes(job.state)) return value;
      return new Promise((resolve, reject) => {
        const settle = (end) => {
          if (end.state === 'completed') resolve(value);
          else reject(Object.assign(new Error(end.error ? end.error.message : end.state), end.error || { code: end.state }));
        };
        if (ended.has(job.id)) { const end = ended.get(job.id); ended.delete(job.id); settle(end); }
        else terminal.set(job.id, settle);
      });
    });
    const adapter = Object.freeze({
      version: 1,
      contract: '1.2',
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
