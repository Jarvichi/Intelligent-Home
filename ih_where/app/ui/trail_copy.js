/* Copy trail: a compact snapshot for Claude to decode. 'WHERE1:' + base64url(no padding) of zlib-deflate (RFC 1950) of compact UTF-8 JSON;
   'WHERE1u:' + base64url of the plain JSON when CompressionStream is missing. Pure functions; ui.js wires the button. */
(function (root) {
  const MAX_TRAIL = 40, LIMIT = 1900;   // Discord allows 2000 characters per message
  const s = (v) => (typeof v === 'string' ? v : '');
  function b64url(bytes) {
    let bin = '';
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  // The snapshot object for one person from the /api/where payload j (j.snapshot is built server-side).
  function build(j, person) {
    const snap = j.snapshot || {}, now = Math.round(snap.now || 0);
    const p = (j.people || []).find((x) => x.person === person) || {};
    const mine = (snap.people || {})[person] || {};
    const trail = (mine.trail || []).slice(0, MAX_TRAIL).map((t) => [Math.max(0, Math.round(now - t[0])), s(t[1]), s(t[2]), s(t[3]), s(t[4])]);
    return {
      v: 1, now: now, ver: s(j.version), who: person,
      ans: { room: p.room || '', conf: s(p.confidence), basis: s(p.basis), txt: s(p.text) },
      trail: trail, act: snap.act || [], ev: snap.ev || [], belief: mine.belief || [], miss: snap.miss || {},
      unassigned: snap.unassigned || 0, health: snap.health || { unknown: [], untrained: 0 }
    };
  }
  async function deflate(bytes) {
    const cs = new CompressionStream('deflate');
    const w = cs.writable.getWriter();
    w.write(bytes); w.close();
    return new Uint8Array(await new Response(cs.readable).arrayBuffer());
  }
  async function pack(obj) {
    const bytes = new TextEncoder().encode(JSON.stringify(obj));
    if (typeof CompressionStream === 'function') return 'WHERE1:' + b64url(await deflate(bytes));
    return 'WHERE1u:' + b64url(bytes);
  }
  // Encode; if the string is too long for one Discord message, drop the oldest trail entries until it fits.
  async function encode(obj) {
    let out = await pack(obj);
    const o = Object.assign({}, obj, { trail: obj.trail.slice() });
    while (out.length > LIMIT && o.trail.length > 1) { o.trail.pop(); out = await pack(o); }
    return out;
  }
  const api = { build: build, encode: encode, pack: pack };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.WhereTrail = api;
})(typeof window !== 'undefined' ? window : globalThis);
