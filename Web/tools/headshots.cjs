// In-game close-up portraits of all four head styles (0 hero, 1 Zhou Wenwang, 2 King Zhou, 3 scholar).
// Usage: node tools/headshots.cjs <tag> [dist=1.15] [fov=24]
const path = require('path'), ROOT = 'file:///' + path.resolve(__dirname, '..').replace(/\\/g, '/') + '/'
const { chromium } = require('playwright')
const tag = process.argv[2] || 'heads'
const dist = parseFloat(process.argv[3] || '1.15')
const fov = parseFloat(process.argv[4] || '24')
;(async () => {
  const b = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', args: ['--use-angle=default'] })
  try {
    const p = await b.newPage({ viewport: { width: 1000, height: 1000 } }), issues = []
    p.on('pageerror', e => { issues.push(e.message); console.log('PAGEERR', e.message) })
    p.on('console', m => { if (m.type() === 'error') { issues.push(m.text().slice(0, 300)); console.log('CONSOLE', m.text().slice(0, 300)) } })
    await p.context().setOffline(true)
    await p.goto(ROOT + 'index.html')
    await p.waitForFunction(() => typeof play === 'function' && typeof vault !== 'undefined')
    const ready = async () => {
      await p.waitForFunction(() => [...vault.values()].every(t => t.image?.complete) && typeof _headTextures !== 'undefined' && Object.values(_headTextures).every(t => t.image?.complete && t.image.naturalWidth > 0))
    }
    const enter = async (ch, xyz, step=0) => {
      await p.evaluate(({ ch, xyz, step }) => {
        if (shotMode) leavePhoto()
        save.name = '海人'; save.xyz = xyz; play(ch, step, true); frameJob = null
        const draw = renderer.render.bind(renderer); renderer.render = () => {}
        for (let i = 0; i < 70; i++) updateRPG(.05)
        renderer.render = draw; for (let i = 0; i < 4; i++) updateRPG(.03)
        glassCam = .6; photoMode(); document.body.classList.add('photoClean')
      }, { ch, xyz, step })
      await ready()
    }
    const shoot = async (name, key, angle=.42) => {
      await p.evaluate(({ key, dist, fov, angle }) => {
        const actor = key === 'hero' ? hero : team[+key.slice(4)]
        const hp = new T.Vector3(), hq = new T.Quaternion()
        actor.head.getWorldPosition(hp); actor.head.getWorldQuaternion(hq)
        const fwd = new T.Vector3(0, 0, -1).applyQuaternion(hq)
        // 24-degree three-quarter view from the character's left
        const ang = angle, ca = Math.cos(ang), sa = Math.sin(ang)
        const dx = fwd.x * ca + fwd.z * sa, dz = -fwd.x * sa + fwd.z * ca
        const target = hp.clone(); target.y += 0.012
        const dy = 0.028
        Object.assign(shotMode, { target, yaw: Math.atan2(dx, dz), tilt: Math.atan2(dy, dist), length: Math.hypot(dist, dy), height: 0, fov, blur: 0, focus: 0, ev: .2 })
        for (const el of document.querySelectorAll('#photo input')) { if (el.dataset.setting in shotMode) { el.value = shotMode[el.dataset.setting]; el.oninput() } }
        photoFrame()
      }, { key, dist, fov, angle })
      await p.waitForTimeout(240)
      await p.evaluate(() => photoFrame())
      await p.waitForTimeout(120)
      await p.screenshot({ path: `docs/media/pbr/head-${tag}-${name}.jpg`, quality: 93 })
    }
    // chapter 3 daylight road: hero + scholar (team[0])
    await enter(3, [-1, 19.85, 0])
    await shoot('0-hero', 'hero')
    await shoot('3-scholar', 'team0')
    // Road encounter, followed by the audience inside the palace.
    await enter(0, [0, 54.9, 0])
    await shoot('1-wenwang', 'team0')
    if(process.argv[5])await shoot('wen-side','team0',1.41)
    await shoot('follower','team1')
    await enter(0,[0,-14.7,0],6)
    await shoot('2-zhouwang','team0')
    if(process.argv[5]){
      await shoot('king-side','team0',-1.35)
      await shoot('king-front','team0',0)
    }
    await shoot('minister','team2')
    await enter(1,[-.95,-31,0],1)
    await shoot('mozi','team0')
    await enter(2,[0,-14.7,0],2)
    await shoot('pontiff','team0')
    await shoot('philosopher','team1')
    await shoot('galileo','team2')
    await enter(3,[0,19.9,0])
    await shoot('scientist','team1')
    await shoot('emperor','team2')
    await enter(4,[-3,19.85,0])
    await shoot('violin','team0')
    await enter(4,[3,-6.15,0],1)
    await shoot('delegate','team1')
    await enter(5,[-1.18,16.85,0])
    await shoot('witness','team0')
    console.log('headshots', tag, 'issues', issues.length)
    if (issues.length) process.exitCode = 2
  } finally { await b.close() }
})().catch(e => { console.error(e); process.exit(1) })
