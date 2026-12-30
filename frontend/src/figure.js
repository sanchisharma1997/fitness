// Draws a person doing an exercise, as simple lines. A pose is where one point of the body is (foot, hip, neck or
// hand) and which way each limb points, in degrees: 0 is right, 90 is down, -90 is up. Limbs keep their length, so
// moving from one pose to the next looks like a real movement. The poses are in exercises.js.
const SIZE = { torso: 32, thigh: 23, shin: 23, upper: 15, fore: 15, toe: 8, neck: 10 }
const go = ([x, y], deg, len) => [x + Math.cos((deg * Math.PI) / 180) * len, y + Math.sin((deg * Math.PI) / 180) * len]
const mix = (a, b, t) => (Array.isArray(a) ? a.map((v, i) => mix(v, b[i], t)) : a + (b - a) * t)
const mirror = (list) => list.map((d) => 180 - d)

function between(a, b, t) {
  const p = {}
  for (const k of Object.keys(a)) p[k] = b[k] === undefined ? a[k] : mix(a[k], b[k], t)
  return p
}

function joints(p, front) {
  const [thigh, shin] = p.leg
  const [upper, fore] = p.arm
  let hip = p.hip
  if (p.neck) hip = go(p.neck, p.torso + 180, SIZE.torso)
  if (p.foot) hip = go(go(p.foot, shin + 180, SIZE.shin), thigh + 180, SIZE.thigh)
  if (p.hand) hip = go(go(go(p.hand, fore + 180, SIZE.fore), upper + 180, SIZE.upper), p.torso + 180, SIZE.torso)
  const neck = go(hip, p.torso, SIZE.torso)
  const side = (n) => { // 1: the near arm and leg, 2: the other ones
    const s = front ? (n === 1 ? 1 : -1) : 0
    const leg = n === 1 ? p.leg : p.leg2 || (front ? mirror(p.leg) : p.leg)
    const arm = n === 1 ? p.arm : p.arm2 || (front ? mirror(p.arm) : p.arm)
    const shoulder = [neck[0] + s * 8, neck[1] + (front ? 3 : 0)]
    const top = [hip[0] + s * 5, hip[1]]
    const elbow = go(shoulder, arm[0], SIZE.upper)
    const knee = go(top, leg[0], SIZE.thigh)
    const ankle = go(knee, leg[1], SIZE.shin)
    const toes = n === 2 && p.toe2 !== undefined ? p.toe2 : p.toe !== undefined ? p.toe : leg[1] - 90
    return { shoulder, elbow, hand: go(elbow, arm[1], SIZE.fore), fore: arm[1], top, knee, ankle, toe: go(ankle, front ? 90 - s * 50 : toes, front ? 5 : SIZE.toe) }
  }
  return { hip, neck, head: go(neck, p.head ?? p.torso, SIZE.neck), one: side(1), two: side(2) }
}

const line = (a, b, w, c) => ({ tag: 'line', c, w, x1: a[0], y1: a[1], x2: b[0], y2: b[1] })
const dot = (at, r, c) => ({ tag: 'circle', c, cx: at[0], cy: at[1], r })

function things(list, j, front) {
  const back = []
  const over = []
  for (const g of list) {
    const at = { hand: j.one.hand, hand2: j.two.hand, neck: j.neck, hip: j.hip, foot: j.one.ankle }[g.at]
    const p = at && [at[0] + (g.off?.[0] || 0), at[1] + (g.off?.[1] || 0)]
    if (g.k === 'bar') over.push(dot(p, g.r || 11, 'plate'), dot(p, 2.4, 'steel'))
    if (g.k === 'grip') over.push(dot(p, 3, 'steel'))
    if (g.k === 'dumb') for (const h of front ? [j.one.hand, j.two.hand] : [p]) over.push(line([h[0] - 5, h[1]], [h[0] + 5, h[1]], 7, 'plate'))
    if (g.k === 'bell') over.push(dot(go(p, j.one.fore, 8), 7, 'plate'))
    if (g.k === 'cable') back.push(line(g.from, p, 1.4, 'steel'))
    if (g.k === 'push') back.push(line(go(p, g.deg - 90, 13), go(p, g.deg + 90, 13), 5, 'gear'))
    if (g.k === 'pad') { // a back rest, just behind the body
      const off = (at) => go(at, j.trunk - 90, 8)
      back.push(line(off(j.hip), off(go(j.neck, j.trunk, 12)), 5, 'gear'))
    }
    if (g.k === 'line') back.push(line(g.a, g.b, g.w || 5, 'gear'))
  }
  return { back, over }
}

export function draw({ poses, gear = [], front = false }, t) {
  const last = poses.length - 1
  const i = Math.max(0, Math.min(last, Math.floor(t)))
  const p = i === last ? poses[last] : between(poses[i], poses[i + 1], t - i)
  const j = joints(p, front)
  j.trunk = p.torso
  const { back, over } = things(gear, j, front)
  const limbs = (s, c) => [line(s.top, s.knee, 7, c), line(s.knee, s.ankle, 6, c), line(s.ankle, s.toe, 5, c)]
  const arm = (s, c) => [line(s.shoulder, s.elbow, 5.5, c), line(s.elbow, s.hand, 5, c)]
  const far = front ? 'body' : 'far'
  return [
    line([4, 112], [116, 112], 2, 'floor'), ...back,
    ...limbs(j.two, far), ...arm(j.two, far),
    ...(front ? [line(j.one.shoulder, j.two.shoulder, 7, 'body')] : []),
    line(j.hip, j.neck, front ? 13 : 10, 'shirt'), dot(j.head, 7.5, 'body'),
    ...limbs(j.one, 'body'), ...arm(j.one, 'body'), ...over,
  ]
}
const TOP = -14
const BOTTOM = 116
export const VIEW = `0 ${TOP} 120 ${BOTTOM - TOP}`
export function snugView(exercise) { // without the empty space above someone lying down
  const tops = exercise.poses.flatMap((_, i) => draw(exercise, i)).map((s) => (s.tag === 'line' ? Math.min(s.y1, s.y2) - s.w / 2 : s.cy - s.r))
  const top = Math.max(TOP, Math.min(50, Math.min(...tops) - 5))
  return `0 ${top} 120 ${BOTTOM - top}`
}
