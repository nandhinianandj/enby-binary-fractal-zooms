#!/usr/bin/env python3
"""
Automated Test Suite for Morphogenesis WebGL Engine
Verifies shader compilation, WebGL linking, UI localization, HTTP headers,
and tests ALL 47 interactive buttons and controls across BOTH Production (/) and Development (/dev) environments.
"""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from playwright.async_api import async_playwright

def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('', 0))
        return s.getsockname()[1]

async def verify_environment_buttons(page, env_name, target_url, errors):
    """
    Exhaustively clicks and tests every single button, pill, tab, toggle,
    and modal control on the given environment (Prod or Dev).
    """
    print(f"\n" + "-"*55)
    print(f"  🔍 RUNNING BUTTON & CONTROL SUITE ON {env_name.upper()} ({target_url})")
    print("-"*55)

    await page.goto(target_url, timeout=30000)
    await page.wait_for_function("state.appReady === true && morphAudio.preloadComplete === true", timeout=15000)
    await asyncio.sleep(0.2)

    # 0. Minimal Uncluttered Default Load Check & Audio Preload Verification
    preload_info = await page.evaluate("""() => ({
        keys: Object.keys(morphAudio.nodes),
        expected: morphAudio._getActiveTrackKeys(),
        playDisabled: document.getElementById('minPlayBtn').disabled,
        zenDisabled: document.getElementById('minZenBtn').disabled,
        cruiseDisabled: document.getElementById('cruiseBtn').disabled,
        topZenDisabled: document.getElementById('topZenBtn').disabled,
        zenCenterDisabled: document.getElementById('zenCenterPlayBtn').disabled,
        hasRiver: typeof FRAG_SRC === 'string' && FRAG_SRC.includes('riverGate'),
        loadingKeysPresent: (
            t('minimal.loading') !== 'minimal.loading' &&
            t('transport.loading') !== 'transport.loading' &&
            t('zen.loadingPrompt') !== 'zen.loadingPrompt' &&
            t('audio.loadingProgress') !== 'audio.loadingProgress'
        ),
    })""")
    expected_track_count = 1 if env_name == "Development" else 6
    if (
        set(preload_info["expected"]).issubset(set(preload_info["keys"]))
        and len(preload_info["expected"]) == expected_track_count
        and not preload_info["playDisabled"]
        and not preload_info["zenDisabled"]
        and not preload_info["cruiseDisabled"]
        and not preload_info["topZenDisabled"]
        and not preload_info["zenCenterDisabled"]
        and not preload_info["hasRiver"]
        and preload_info["loadingKeysPresent"]
    ):
        print(f"  ✓ [{env_name}] Page/audio preload complete ({len(preload_info['expected'])} tracks), Play unlocked, river overlay removed")
    else:
        errors.append(f"[{env_name}] Preload/cleanup check failed: {preload_info}")
    default_state = await page.evaluate("""() => ({
        headerHidden: document.getElementById('topHeaderBar').classList.contains('ui-force-hidden'),
        bottomHidden: document.getElementById('bottomHudContainer').classList.contains('ui-force-hidden'),
        floatHidden: document.getElementById('floatingShowUIBtn').classList.contains('ui-force-hidden'),
        minVisible: !document.getElementById('minimalControlsBar').classList.contains('ui-force-hidden'),
        thanksVisible: !document.getElementById('thanksLink').classList.contains('ui-force-hidden'),
        resetPanHidden: document.getElementById('minResetPanBtn').classList.contains('ui-force-hidden'),
        controlsExpanded: state.controlsExpanded,
    })""")
    if all([
        default_state["headerHidden"],
        default_state["bottomHidden"],
        default_state["floatHidden"],
        default_state["minVisible"],
        default_state["thanksVisible"],
        default_state["resetPanHidden"],
        not default_state["controlsExpanded"],
    ]):
        print(f"  ✓ [{env_name}] Minimal default load verified (full HUD hidden, minimal dock + Support visible)")
    else:
        errors.append(f"[{env_name}] Minimal default load state failed: {default_state}")

    # 0b. Minimal Bar Interactions (Play/Pause, Zoom In/Out, Pan Toggle + Reset)
    min_play = await page.wait_for_selector("#minPlayBtn", timeout=3000)
    await min_play.click()
    await asyncio.sleep(0.1)
    mp_on = await page.evaluate("state.autoCruise")
    await min_play.click()
    await asyncio.sleep(0.1)
    mp_off = await page.evaluate("state.autoCruise")

    # Spatial zoom (must zoom state.targetViewZoom without moving timeline state.targetZoomZ!)
    tz_before = await page.evaluate("state.targetZoomZ")
    vz_before = await page.evaluate("state.targetViewZoom")
    await (await page.wait_for_selector("#minZoomInBtn")).click()
    await (await page.wait_for_selector("#minZoomInBtn")).click()
    vz_in = await page.evaluate("state.targetViewZoom")
    tz_after_in = await page.evaluate("state.targetZoomZ")
    reset_zoom_vis = await page.evaluate("!document.getElementById('minResetPanBtn').classList.contains('ui-force-hidden')")
    await (await page.wait_for_selector("#minZoomOutBtn")).click()
    await (await page.wait_for_selector("#minZoomOutBtn")).click()
    vz_out = await page.evaluate("state.targetViewZoom")

    min_pan = await page.wait_for_selector("#minPanBtn")
    await min_pan.click()
    pan_on = await page.evaluate("state.panMode && document.getElementById('glCanvas').classList.contains('pan-mode-active')")
    await page.keyboard.press("ArrowRight")
    await asyncio.sleep(0.1)
    panned_state = await page.evaluate("({ x: state.targetPanX, resetVis: !document.getElementById('minResetPanBtn').classList.contains('ui-force-hidden') })")
    await (await page.wait_for_selector("#minResetPanBtn")).click()
    await asyncio.sleep(0.1)
    reset_state = await page.evaluate("({ x: state.targetPanX, vz: state.targetViewZoom, resetHidden: document.getElementById('minResetPanBtn').classList.contains('ui-force-hidden') })")
    await min_pan.click()
    pan_off = await page.evaluate("!state.panMode")

    if (mp_on and not mp_off
        and vz_in > vz_before * 1.8 and abs(tz_after_in - tz_before) < 0.001
        and reset_zoom_vis and vz_out < vz_in * 0.6
        and pan_on and panned_state["x"] > 0.05 and panned_state["resetVis"]
        and abs(reset_state["x"]) < 0.001 and abs(reset_state["vz"] - 1.0) < 0.001
        and reset_state["resetHidden"] and pan_off):
        print(f"  ✓ [{env_name}] Minimal controls passed (spatial zoom, pan toggle, reset view, timeline unchanged)")
    else:
        errors.append(f"[{env_name}] Minimal controls failed: vz=({vz_before},{vz_in},{vz_out}), tz=({tz_before},{tz_after_in}), pan={panned_state}, reset={reset_state}")

    # 0c. Pure Zen Mode from Minimal Bar (zero controls, auto-plays & loops)
    await (await page.wait_for_selector("#minZenBtn")).click()
    await asyncio.sleep(0.2)
    zen_entry = await page.evaluate("""() => {
        const wrap = document.getElementById('zenCenterControlWrap');
        return {
            zenMode: state.zenMode,
            autoCruise: state.autoCruise,
            minHidden: document.getElementById('minimalControlsBar').classList.contains('ui-force-hidden'),
            headerHidden: document.getElementById('topHeaderBar').classList.contains('ui-force-hidden'),
            bottomHidden: document.getElementById('bottomHudContainer').classList.contains('ui-force-hidden'),
            thanksHidden: document.getElementById('thanksLink').classList.contains('ui-force-hidden'),
            wrapOpacity: getComputedStyle(wrap).opacity,
            wrapPE: getComputedStyle(wrap).pointerEvents,
        };
    }""")
    # Verify looping at TOTAL_Z in Zen Mode (wait for render frames rather than fixed sleep)
    await page.evaluate("state.cruiseDir = 1; state.zoomZ = TOTAL_Z - 0.05; state.targetZoomZ = TOTAL_Z - 0.05; state.lastFrameTime = performance.now() - 100;")
    try:
        await page.wait_for_function("state.autoCruise && state.targetZoomZ < TOTAL_Z * 0.5", timeout=10000)
        zen_looped = True
    except Exception:
        zen_looped = False
    # Exit Zen Mode with Escape and confirm return to minimal dock
    await page.keyboard.press("Escape")
    await asyncio.sleep(0.2)
    zen_after_esc = await page.evaluate("({ zen: state.zenMode, minVis: !document.getElementById('minimalControlsBar').classList.contains('ui-force-hidden'), thanksVis: !document.getElementById('thanksLink').classList.contains('ui-force-hidden') })")
    # Pause playback before running expanded controls suite
    await page.evaluate("if (state.autoCruise) toggleCruise(); state.zoomZ = 0; state.targetZoomZ = 0;")

    if (zen_entry["zenMode"] and zen_entry["autoCruise"]
        and zen_entry["minHidden"] and zen_entry["headerHidden"]
        and zen_entry["bottomHidden"] and zen_entry["thanksHidden"]
        and zen_entry["wrapOpacity"] == "0" and zen_entry["wrapPE"] == "none"
        and zen_looped and not zen_after_esc["zen"]
        and zen_after_esc["minVis"] and zen_after_esc["thanksVis"]):
        print(f"  ✓ [{env_name}] Pure Zen Mode verified (zero controls, auto-plays, loops seamlessly, Esc exits to minimal)")
    else:
        errors.append(f"[{env_name}] Pure Zen Mode check failed: entry={zen_entry}, looped={zen_looped}, afterEsc={zen_after_esc}")

    # 0d. Expand Full Studio Controls for Exhaustive Suite
    await (await page.wait_for_selector("#minShowControlsBtn")).click()
    await asyncio.sleep(0.2)
    expanded_ok = await page.evaluate("state.controlsExpanded && !document.getElementById('topHeaderBar').classList.contains('ui-force-hidden') && !document.getElementById('bottomHudContainer').classList.contains('ui-force-hidden') && document.getElementById('minimalControlsBar').classList.contains('ui-force-hidden')")
    if not expanded_ok:
        errors.append(f"[{env_name}] Expanding full controls via #minShowControlsBtn failed")
    else:
        print(f"  ✓ [{env_name}] Full controls expanded via #minShowControlsBtn")

    # 1. Environment Badge & Switcher Link Check
    if env_name == "Production":
        has_dev_badge = await page.evaluate("!!document.getElementById('devBadge')")
        dev_link = await page.query_selector('a[href="/dev"]')
        if has_dev_badge or not dev_link:
            errors.append(f"[{env_name}] Prod should not have devBadge and must have link to /dev")
        else:
            print(f"  ✓ [{env_name}] Environment header correctly links to Dev (/dev)")
    else:
        has_dev_badge = await page.evaluate("!!document.getElementById('devBadge')")
        prod_link = await page.query_selector('a[href="/"]')
        badge_text = await page.evaluate("document.getElementById('devBadge')?.textContent || ''")
        if not has_dev_badge or not prod_link or "DEV" not in badge_text:
            errors.append(f"[{env_name}] Dev must show devBadge ('DEV') and link to /")
        else:
            print(f"  ✓ [{env_name}] Environment header correctly displays '{badge_text}' and links to Prod (/)")

    # 2. Pure Zen Mode Buttons from Expanded Header (wakes controls on pointer move)
    zen_btn = await page.wait_for_selector("#topZenBtn", timeout=3000)
    await zen_btn.click()
    await asyncio.sleep(0.2)
    zen_active = await page.evaluate("state.zenMode")
    overlay_visible = await page.evaluate("!document.getElementById('zenModeOverlay').classList.contains('ui-force-hidden')")
    thanks_hidden_zen = await page.evaluate("document.getElementById('thanksLink').classList.contains('ui-force-hidden')")

    # Move pointer to briefly wake the hidden Zen overlay controls
    await page.mouse.move(400, 300)
    await asyncio.sleep(0.2)
    zen_play = await page.wait_for_selector("#zenCenterPlayBtn", timeout=3000)
    await zen_play.click()
    await asyncio.sleep(0.1)
    cruise_off = await page.evaluate("!state.autoCruise")
    await zen_play.click()
    await asyncio.sleep(0.1)
    cruise_on = await page.evaluate("state.autoCruise")

    zen_exit = await page.wait_for_selector("#zenExitBtn", timeout=3000)
    await zen_exit.click()
    await asyncio.sleep(0.2)
    zen_inactive = await page.evaluate("state.zenMode")
    header_restored = await page.evaluate("!document.getElementById('topHeaderBar').classList.contains('ui-force-hidden')")
    thanks_restored_zen = await page.evaluate("!document.getElementById('thanksLink').classList.contains('ui-force-hidden')")
    # Stop autoCruise before testing transport toggle below
    await page.evaluate("if (state.autoCruise) toggleCruise();")

    if zen_active and overlay_visible and thanks_hidden_zen and cruise_on and cruise_off and not zen_inactive and header_restored and thanks_restored_zen:
        print(f"  ✓ [{env_name}] Zen buttons passed (#topZenBtn, pointer wake, #zenCenterPlayBtn, #zenExitBtn)")
    else:
        errors.append(f"[{env_name}] Zen mode button interaction failed")

    # 3. Transport Controls & Speed Presets (8 clicks)
    cruise_btn = await page.wait_for_selector("#cruiseBtn")
    await cruise_btn.click()
    await asyncio.sleep(0.1)
    c1 = await page.evaluate("state.autoCruise")
    await cruise_btn.click()
    await asyncio.sleep(0.1)
    c2 = await page.evaluate("state.autoCruise")

    speeds_ok = True
    for spd_id, val in [("spd05", 0.5), ("spd10", 1.0), ("spd20", 2.0), ("spd40", 4.0)]:
        s_btn = await page.wait_for_selector(f"#{spd_id}")
        await s_btn.click()
        cur_spd = await page.evaluate("state.cruiseSpeed")
        if abs(cur_spd - val) > 0.01:
            speeds_ok = False

    dir_btn = await page.wait_for_selector("#dirBtn")
    d_initial = await page.evaluate("state.cruiseDir")
    await dir_btn.click()
    d_inverted = await page.evaluate("state.cruiseDir")
    await dir_btn.click()
    d_restored = await page.evaluate("state.cruiseDir")

    if c1 and not c2 and speeds_ok and (d_initial != d_inverted) and (d_initial == d_restored):
        print(f"  ✓ [{env_name}] Transport & Speed pills passed (#cruiseBtn, 0.5x..4x, #dirBtn)")
    else:
        errors.append(f"[{env_name}] Transport or speed controls failed")

    # 4. UI Collapse & Reseed Buttons (5 clicks)
    hide_top_btn = await page.wait_for_selector("#topToggleUIBtn")
    await hide_top_btn.click()
    await asyncio.sleep(0.15)
    hud_h1 = await page.evaluate("document.getElementById('bottomHudContainer').classList.contains('ui-force-hidden')")
    float_btn = await page.wait_for_selector("#floatingShowUIBtn")
    await float_btn.click()
    await asyncio.sleep(0.15)
    hud_r1 = await page.evaluate("!document.getElementById('bottomHudContainer').classList.contains('ui-force-hidden')")

    bottom_hide = await page.wait_for_selector("#bottomHideUIBtn")
    await bottom_hide.click()
    await asyncio.sleep(0.15)
    hud_h2 = await page.evaluate("document.getElementById('bottomHudContainer').classList.contains('ui-force-hidden')")
    await float_btn.click()
    await asyncio.sleep(0.15)
    hud_r2 = await page.evaluate("!document.getElementById('bottomHudContainer').classList.contains('ui-force-hidden')")

    s_before = await page.evaluate("state.seed")
    reseed_btn = await page.wait_for_selector("button[onclick*='reseedApp()']")
    await reseed_btn.click()
    s_after = await page.evaluate("state.seed")

    if hud_h1 and hud_r1 and hud_h2 and hud_r2 and (s_before != s_after):
        print(f"  ✓ [{env_name}] UI collapse & Mutate Seed passed (#topToggleUIBtn, #floatingShowUIBtn, #bottomHideUIBtn, reseed)")
    else:
        errors.append(f"[{env_name}] UI collapse or seed mutation failed")

    # 4b. Return to Minimal View via #topMinimalBtn and expand back
    await (await page.wait_for_selector("#topMinimalBtn")).click()
    await asyncio.sleep(0.15)
    returned_minimal = await page.evaluate("!state.controlsExpanded && !document.getElementById('minimalControlsBar').classList.contains('ui-force-hidden') && document.getElementById('topHeaderBar').classList.contains('ui-force-hidden')")
    await (await page.wait_for_selector("#minShowControlsBtn")).click()
    await asyncio.sleep(0.15)
    if returned_minimal:
        print(f"  ✓ [{env_name}] Minimal View round-trip passed (#topMinimalBtn <-> #minShowControlsBtn)")
    else:
        errors.append(f"[{env_name}] #topMinimalBtn failed to return to minimal view")

    # 5. Stage Switcher Tabs (3 clicks)
    stage_tabs = [("#tabStage2", 350 if env_name == "Development" else 210),
                  ("#tabStage3", 715 if env_name == "Development" else 585),
                  ("#tabStage1", 0)]
    tabs_ok = True
    for tab_id, z_target in stage_tabs:
        tab_elem = await page.wait_for_selector(tab_id)
        await tab_elem.click()
        z_val = await page.evaluate("state.targetZoomZ")
        if abs(z_val - z_target) > 1.0:
            tabs_ok = False
    if tabs_ok:
        print(f"  ✓ [{env_name}] Stage Tabs I, II, III passed (#tabStage1..3)")
    else:
        errors.append(f"[{env_name}] Stage switcher tabs failed")

    # 6. All 16 Phase Stepper Breadcrumb Buttons (16 clicks)
    phase_targets = [
        ("#stepP1", 0), ("#stepP2", 55), ("#stepP3", 95), ("#stepP4", 135),
        ("#stepP5", 168), ("#stepP6", 220), ("#stepP7", 320), ("#stepP8", 420),
        ("#stepP9", 515), ("#stepP10", 595), ("#stepP11", 665), ("#stepP12", 735),
        ("#stepP13", 795), ("#stepP14", 860), ("#stepP15", 930), ("#stepP16", 990)
    ]
    if env_name == "Development":
        phase_targets = phase_targets[:5] + [("#stepP5b", 225)] + [
            (button, target + 130) for button, target in phase_targets[5:]
        ]
    steppers_ok = True
    for step_id, exp_z in phase_targets:
        step_btn = await page.wait_for_selector(step_id)
        await step_btn.click()
        z_val = await page.evaluate("state.targetZoomZ")
        if abs(z_val - exp_z) > 1.0:
            steppers_ok = False
            errors.append(f"[{env_name}] {step_id} failed to jump to Z={exp_z} (actual={z_val})")
    if steppers_ok:
        print(f"  ✓ [{env_name}] All 16 Phase Steppers passed (#stepP1 through #stepP16)")

    # 7. Simulation Toggles & Controls (3 clicks)
    life_btn = await page.wait_for_selector("#btnToggleLife")
    l_init = await page.evaluate("state.lifeEnabled")
    await life_btn.click()
    l_after = await page.evaluate("state.lifeEnabled")

    rand_life = await page.wait_for_selector("button[onclick*='randomizeBinaryLife()']")
    await rand_life.click()

    drift_btn = await page.wait_for_selector("#btnToggleDrift")
    dr_init = await page.evaluate("state.colorDrift")
    await drift_btn.click()
    dr_after = await page.evaluate("state.colorDrift")

    if (l_init != l_after) and (dr_init != dr_after):
        print(f"  ✓ [{env_name}] Simulation Toggles passed (#btnToggleLife, randomizeLife, #btnToggleDrift)")
    else:
        errors.append(f"[{env_name}] Life or color drift toggles failed")

    # 8. Header Fly.io Removal & Top-Right Just a Thanks Support Pill Check
    fly_header_btn = await page.query_selector("button[onclick*='openFlyModal()']")
    if fly_header_btn is not None:
        errors.append(f"[{env_name}] Fly.io button should be removed from header bar")

    thanks_el = await page.wait_for_selector("#thanksLink", timeout=3000)
    thanks_info = await page.evaluate("""() => {
        const el = document.getElementById('thanksLink');
        const header = document.getElementById('topHeaderBar');
        const r = el.getBoundingClientRect();
        const hr = header.getBoundingClientRect();
        const cs = getComputedStyle(el);
        return {
            href: el.getAttribute('href'),
            target: el.getAttribute('target'),
            rel: el.getAttribute('rel') || '',
            text: el.innerText.trim(),
            title: el.getAttribute('title') || '',
            pointerEvents: cs.pointerEvents,
            box: { x: r.left, y: r.top, right: r.right, bottom: r.bottom, w: r.width, h: r.height },
            headerRight: hr.right,
            vw: window.innerWidth
        };
    }""")

    expected_title = await page.evaluate("t('transport.thanksTitle')")
    expected_label = await page.evaluate("t('transport.thanksBtn')")
    thanks_ok = (
        thanks_info["href"] == "https://justathanks.com/thavasimuni"
        and thanks_info["target"] == "_blank"
        and "noopener" in thanks_info["rel"]
        and "noreferrer" in thanks_info["rel"]
        and thanks_info["pointerEvents"] != "none"
        and thanks_info["box"]["w"] > 40
        and thanks_info["box"]["h"] >= 32
        and thanks_info["box"]["y"] <= 24
        and thanks_info["box"]["right"] >= thanks_info["vw"] - 24
        and thanks_info["headerRight"] <= thanks_info["box"]["x"]
        and expected_label in thanks_info["text"]
        and thanks_info["title"] == expected_title
    )

    if fly_header_btn is None and thanks_ok:
        print(f"  ✓ [{env_name}] Top-right Thanks pill verified (href, _blank, top-right, no Fly.io header btn)")
    else:
        errors.append(f"[{env_name}] Top-right Thanks pill check failed: {thanks_info}")

    # 8b. Audio Preference Default-On & Toggle Check
    audio_btn = await page.wait_for_selector("#audio-toggle", timeout=3000)
    a_init_wanted = await page.evaluate("morphAudio.wanted")
    a_init_pressed = await audio_btn.get_attribute("aria-pressed")
    a_init_text = (await audio_btn.inner_text()).strip()
    await audio_btn.click()
    a_after_wanted = await page.evaluate("morphAudio.wanted")
    a_after_pressed = await audio_btn.get_attribute("aria-pressed")
    a_after_text = (await audio_btn.inner_text()).strip()
    await audio_btn.click()
    a_restored_wanted = await page.evaluate("morphAudio.wanted")
    if (
        a_init_wanted is True
        and a_init_pressed == "true"
        and "On" in a_init_text
        and a_after_wanted is False
        and a_after_pressed == "false"
        and "Off" in a_after_text
        and a_restored_wanted is True
    ):
        print(f"  ✓ [{env_name}] Audio toggle defaults to On and toggles cleanly (#audio-toggle)")
    else:
        errors.append(
            f"[{env_name}] Audio toggle check failed: init=({a_init_wanted}, {a_init_pressed}, {a_init_text}), "
            f"after=({a_after_wanted}, {a_after_pressed}, {a_after_text}), restored={a_restored_wanted}"
        )

    # 9. Cross-Environment Navigation Link Click (1 click)
    if env_name == "Production":
        nav_link = await page.wait_for_selector('a[href="/dev"]')
        await nav_link.click(timeout=60000)
        await asyncio.sleep(0.5)
        cur_url = page.url
        has_dev_badge_now = await page.evaluate("!!document.getElementById('devBadge')")
        if "/dev" in cur_url and has_dev_badge_now:
            print(f"  ✓ [{env_name}] Navigated successfully to Development (/dev) via header link")
        else:
            errors.append(f"[{env_name}] Clicking /dev link did not arrive at dev environment")
    else:
        nav_link = await page.wait_for_selector('a[href="/"]')
        await nav_link.click(timeout=60000)
        await asyncio.sleep(0.5)
        cur_url = page.url
        has_dev_badge_now = await page.evaluate("!!document.getElementById('devBadge')")
        if cur_url.rstrip('/').endswith(f":{port}") and not has_dev_badge_now:
            print(f"  ✓ [{env_name}] Navigated successfully to Production (/) via header link")
        else:
            errors.append(f"[{env_name}] Clicking / link did not arrive at prod environment")

async def run_tests():
    global port
    port = str(find_free_port())
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    server = subprocess.Popen(
        ['node', 'server.js'],
        cwd=root_dir,
        env=dict(os.environ, PORT=port),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    time.sleep(0.8)

    errors = []
    passed_tests = []

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=['--use-gl=angle', '--use-angle=swiftshader', '--no-sandbox']
            )
            context = await browser.new_context(permissions=['clipboard-read', 'clipboard-write'])
            page = await context.new_page()

            console_logs = []
            page_errors = []
            page.on("console", lambda msg: console_logs.append(f"[{msg.type}] {msg.text}"))
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # HTTP Routing & Headers Verification
            print(f"🚀 Verifying HTTP Endpoints on http://localhost:{port}/ ...")
            prod_req = urllib.request.Request(f"http://localhost:{port}/")
            with urllib.request.urlopen(prod_req) as prod_resp:
                prod_status = prod_resp.status
                prod_env = prod_resp.headers.get("X-Environment")

            dev_req = urllib.request.Request(f"http://localhost:{port}/dev")
            with urllib.request.urlopen(dev_req) as dev_resp:
                dev_status = dev_resp.status
                dev_env = dev_resp.headers.get("X-Environment")
                dev_cache = dev_resp.headers.get("Cache-Control")

            health_req = urllib.request.Request(f"http://localhost:{port}/healthz")
            with urllib.request.urlopen(health_req) as health_resp:
                health_data = json.loads(health_resp.read().decode('utf-8'))

            if (prod_status == 200 and prod_env == 'production' and
                dev_status == 200 and dev_env == 'development' and
                'no-cache' in (dev_cache or '') and
                health_data.get('endpoints', {}).get('development') == '/dev'):
                passed_tests.append("HTTP Endpoint Routing & Headers")
                print("  ✓ / -> 200 OK [X-Environment: production]")
                print("  ✓ /dev -> 200 OK [X-Environment: development, no-cache]")
                print(f"  ✓ /healthz -> 200 OK {health_data['endpoints']}")
            else:
                errors.append(f"Endpoint checks failed: prod_env={prod_env}, dev_env={dev_env}")

            # Verify WebGL Shaders & UI Localization
            await page.goto(f"http://localhost:{port}/", timeout=30000)
            await asyncio.sleep(1.0)
            shader_errs = [l for l in console_logs if "shader" in l.lower() or "not linked" in l.lower() or "not valid" in l.lower()]
            if shader_errs:
                errors.append(f"Shader errors: {shader_errs}")
            else:
                passed_tests.append("WebGL Shader Compilation & Linking")
                print("  ✓ WebGL Shaders compiled & linked with 0 errors")

            i18n_ok = await page.evaluate("typeof t === 'function' && t('app.title') === 'MORPHOGENESIS'")
            if i18n_ok:
                passed_tests.append("UI Localization System")
                print("  ✓ Localization dictionary loaded")
            else:
                errors.append("Localization dictionary failed to load")

            # Exhaustive Button Clicks on Production (/)
            await verify_environment_buttons(page, "Production", f"http://localhost:{port}/", errors)
            if not errors:
                passed_tests.append("All 47 Button Clicks on Production (/)")

            # Exhaustive Button Clicks on Development (/dev)
            pre_dev_error_count = len(errors)
            await verify_environment_buttons(page, "Development", f"http://localhost:{port}/dev", errors)
            if len(errors) == pre_dev_error_count:
                passed_tests.append("All 47 Button Clicks on Development (/dev)")

            await browser.close()
    finally:
        server.kill()

    print("\n" + "=" * 60)
    print("TEST SUITE SUMMARY:")
    for t_name in passed_tests:
        print(f"  [PASS] {t_name}")
    print("=" * 60)

    if errors:
        print(f"\n❌ {len(errors)} ERROR(S) DETECTED:")
        for err in errors:
            print(f"  - {err}")
        return False
    else:
        print(f"\n🎉 ALL BUTTON CLICKS & CONTROLS VERIFIED ON BOTH PROD AND DEV!")
        return True

if __name__ == '__main__':
    success = asyncio.run(run_tests())
    sys.exit(0 if success else 1)
