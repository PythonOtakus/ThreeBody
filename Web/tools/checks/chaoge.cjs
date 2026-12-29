// Chaoge map check: offline load ?chaoge=A, per-landmark in-game shots, overview, map overlay, walk test, perf.
// Usage: node tools/checks/chaoge.cjs [tag]
const path = require('path'), ROOT = 'file:///' + path.resolve(__dirname, '../..').replace(/\\/g, '/') + '/'
const { chromium } = require('playwright')
const fs = require('fs')
const tag = process.argv[2] || 'v1'
const out = 'docs/media/chaoge/in-game'
fs.mkdirSync(path.resolve(__dirname, '../..', out), { recursive: true })
const SHOTS = {
  A: { cam: [-712, 13.9, 211.5, -698, 12.6, 199] },
  B: { cam: [-524, 27.4, 108, -494, 24.4, 92] },
  C: { cam: [-271, 12.8, 177, -291, 9.4, 152] },
  D: { cam: [-25, 39.5, 32, -58, 32.6, 16] },
  E: { cam: [225, 66.8, -88, 224, 64.8, -110] },
  F: { cam: [392, 36.5, 11, 487, 34, -113] },
  G: { cam: [625, 44, -107, 668, 56, -171] },
  H: { cam: [477, 24, -268, 523, 21.5, -274] }
}
;(async () => {
  const b = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', args: ['--use-angle=default'] })
  try {
    const p = await b.newPage({ viewport: { width: 1280, height: 720 } }), issues = []
    p.on('pageerror', e => { issues.push(e.message); console.log('PAGEERR', e.message) })
    p.on('console', m => { if (m.type() === 'error') { issues.push(m.text().slice(0, 240)); console.log('CONSOLE', m.text().slice(0, 240)) } })
    await p.context().setOffline(true)
    await p.goto(ROOT + 'index.html?chaoge=A')
    await p.waitForFunction(() => window.chaogeDebug && chaogeDebug.state())
    await p.waitForTimeout(2800)
    const perf = await p.evaluate(() => new Promise(res => {
      let n = 0, last = performance.now(), ts = []
      function tick(now) { if (n > 0) ts.push(now - last); last = now; if (++n <= 40) requestAnimationFrame(tick); else res(ts.slice(5)) }
      requestAnimationFrame(tick)
    }))
    const avg = perf.reduce((a, b) => a + b, 0) / perf.length
    console.log('fps~', (1000 / avg).toFixed(1), 'avg ms', avg.toFixed(1), 'max', Math.max(...perf).toFixed(1))
    for (const id of Object.keys(SHOTS)) {
      await p.evaluate(c => { document.body.classList.add('cg-clean'); chaogeDebug.setCam(...c) }, SHOTS[id].cam)
      await p.waitForTimeout(650)
      await p.screenshot({ path: path.resolve(__dirname, '../..', out, `cg-${tag}-${id}.jpg`), quality: 92 })
    }
    for (const [name,x,z] of [['dust',-706,201],['frost',-204,134],['gravel',-56,26],['shore',58,-23]]){
      await p.evaluate(([x,z])=>{
        const y=cg.world.floor(x,z)
        chaogeDebug.setCam(x,y+1.42,z,x+.68,cg.world.floor(x+.68,z-2.6),z-2.6)
      },[x,z])
      await p.waitForTimeout(420)
      await p.screenshot({path:path.resolve(__dirname,'../..',out,`cg-${tag}-${name}.jpg`),quality:95})
    }
    // Overview from high south-west (pitch ~-45°, fills the frame with terrain like docs/media/chaoge/terrain.png): both lakes, pendulum field and pyramid.
    await p.evaluate(() => chaogeDebug.setCam(-30, 520, 280, 265, 20, -95))
    await p.waitForTimeout(750)
    await p.screenshot({ path: path.resolve(__dirname, '../..', out, `cg-${tag}-overview.jpg`), quality: 92 })
    // North-up aerial for comparison with terrain.png.
    await p.evaluate(() => chaogeDebug.setCam(0, 880, 190, 0, 35, 0))
    await p.waitForTimeout(750)
    await p.screenshot({ path: path.resolve(__dirname, '../..', out, `cg-${tag}-north.jpg`), quality: 94 })
    // Closer aerial view of pyramid and pendulum array.
    await p.evaluate(() => chaogeDebug.setCam(490, 118, -10, 655, 55, -178))
    await p.waitForTimeout(650)
    await p.screenshot({ path: path.resolve(__dirname, '../..', out, `cg-${tag}-pyramid.jpg`), quality: 92 })
    // Full route map overlay.
    await p.evaluate(() => { document.body.classList.remove('cg-clean'); chaogeDebug.fly(); chaogeDebug.map() })
    await p.waitForTimeout(450)
    await p.screenshot({ path: path.resolve(__dirname, '../..', out, `cg-${tag}-map.jpg`), quality: 92 })
    await p.evaluate(() => { chaogeDebug.map() })
    const walk = await p.evaluate(async () => {
      chaogeDebug.go('A'); document.body.classList.remove('cg-clean')
      const before = chaogeDebug.state()
      window.dispatchEvent(new KeyboardEvent('keydown', { code: 'KeyW', bubbles: true }))
      await new Promise(r => setTimeout(r, 1900))
      window.dispatchEvent(new KeyboardEvent('keyup', { code: 'KeyW', bubbles: true }))
      const after = chaogeDebug.state()
      return { moved: Math.hypot(after.x - before.x, after.z - before.z), before: [before.x, before.z], after: [after.x, after.z] }
    })
    console.log('walk moved', walk.moved.toFixed(1), 'm')
    if (walk.moved < 2) { console.log('WALK_FAIL'); process.exitCode = 3 }
    console.log('chaoge check done, issues', issues.length)
    if (issues.length) process.exitCode = 2
  } finally { await b.close() }
})().catch(e => { console.error(e); process.exit(1) })
