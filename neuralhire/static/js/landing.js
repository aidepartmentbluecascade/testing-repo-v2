
// ─── HERO WORD REVEAL ───────────────────────────────────────────────
window.addEventListener('load', () => {
    document.querySelectorAll('.hero-h1 .word').forEach((w, i) => {
        setTimeout(() => w.classList.add('visible'), 200 + i * 130);
    });
});

// ─── NAV SCROLL ─────────────────────────────────────────────────────
const navbar = document.getElementById('navbar');
window.addEventListener('scroll', () => {
    navbar.classList.toggle('scrolled', window.scrollY > 80);
}, { passive: true });

// ─── INTERSECTION OBSERVER (section reveals) ─────────────────────────
const io = new IntersectionObserver((entries) => {
    entries.forEach(e => { if (e.isIntersecting) e.target.classList.add('visible'); });
}, { threshold: 0.12 });
document.querySelectorAll('.reveal').forEach(el => io.observe(el));

// ─── SMOOTH SCROLL FOR PILLS ─────────────────────────────────────────
function scrollTo(id) { document.getElementById(id).scrollIntoView({ behavior: 'smooth' }); }

// ─── WAVEFORM BARS ───────────────────────────────────────────────────
(function buildWave() {
    const g = document.getElementById('waveform'); if (!g) return;
    const zones = ['hot', 'hot', 'hot', 'warm', 'warm', 'warm', 'warm', 'cool', 'cool', 'cool', 'cool', 'cool'];
    const heights = [18, 28, 42, 22, 35, 30, 18, 44, 60, 52, 38, 24, 46, 58, 48, 36, 28, 20, 38, 50, 44, 32];
    const barW = 10, gap = 3, total = heights.length;
    heights.forEach((h, i) => {
        const zone = i < 5 ? 'hot' : i < 9 ? 'warm' : 'cool';
        const r = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        r.setAttribute('x', i * (barW + gap));
        r.setAttribute('y', (90 - h) / 2);
        r.setAttribute('width', barW);
        r.setAttribute('height', h);
        r.setAttribute('rx', 3);
        r.classList.add('wave-bar', zone);
        r.style.animationDelay = (i * .06) + 's';
        r.style.animation = `wave-bounce 2.4s ease-in-out ${(i * .08)}s infinite`;
        g.appendChild(r);
    });
    const style = document.createElement('style');
    style.textContent = `@keyframes wave-bounce{0%,100%{transform:scaleY(1)}50%{transform:scaleY(1.35)}}#waveform rect{transform-origin:center}`;
    document.head.appendChild(style);
})();

// ─── CANVAS 2D MAGNETIC VORTEX ─────────────────────────────────────────
(function initVortex() {
    const canvas = document.getElementById('vortex-canvas');
    const wrapper = document.getElementById('vortex-wrapper');
    const bgGlow = document.getElementById('vortex-bg-glow');
    if (!canvas || !wrapper) return;

    const ctx = canvas.getContext('2d');

    // ── Canvas resize ─────────────────────────────────────────────
    function resizeCanvas() {
        canvas.width = window.innerWidth;
        canvas.height = window.innerHeight;
    }
    resizeCanvas();
    window.addEventListener('resize', resizeCanvas);

    // ── Vortex draw function ───────────────────────────────────────
    const isMobile = window.innerWidth <= 768;
    const STEPS = isMobile ? 60 : 100;

    function drawVortex(cx, cy, baseR, rings, speed, opacity, t) {
        ctx.save();
        ctx.globalAlpha = Math.max(0, opacity);

        for (let r = 0; r < rings; r++) {
            const prog = r / rings;
            const rad = baseR * (0.12 + prog * 0.88);
            const twist = t * speed * (1.6 - prog * 0.7) + prog * Math.PI * 2;

            ctx.beginPath();
            for (let i = 0; i <= STEPS; i++) {
                const angle = (i / STEPS) * Math.PI * 2 + twist;
                const wobble = Math.sin(angle * 3 + t * 2.2 + r * 0.8)
                    * (baseR * 0.035 + prog * baseR * 0.09);
                const rr = rad + wobble;
                const px = cx + Math.cos(angle) * rr;
                const py = cy + Math.sin(angle) * rr;
                i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
            }
            ctx.closePath();

            const red = Math.floor(55 + prog * 180);
            const green = Math.floor(2 + prog * 14);
            const alpha = 0.18 + prog * 0.40;
            ctx.strokeStyle = `rgba(${red},${green},8,${alpha})`;
            ctx.lineWidth = 1.2 + prog * 1.1;
            ctx.stroke();
        }

        // Core radial glow
        const coreR = baseR * 0.20;
        const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, coreR);
        grad.addColorStop(0, 'rgba(230,55,22,0.40)');
        grad.addColorStop(0.5, 'rgba(160,25,10,0.15)');
        grad.addColorStop(1, 'rgba(0,0,0,0.00)');
        ctx.beginPath();
        ctx.arc(cx, cy, coreR, 0, Math.PI * 2);
        ctx.fillStyle = grad;
        ctx.fill();

        // Center dot
        ctx.beginPath();
        ctx.arc(cx, cy, 3.5, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(255,110,50,0.95)';
        ctx.fill();

        ctx.restore();
    }

    // ── Easing ────────────────────────────────────────────────────
    function easeLinear(t) { return t; }
    function easeCubicOut(t) { return 1 - Math.pow(1 - t, 3); }
    function easeCubicInOut(t) { return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }
    function applyEase(t, type) {
        if (type === 'cubicOut') return easeCubicOut(t);
        if (type === 'cubicInOut') return easeCubicInOut(t);
        return easeLinear(t);
    }
    function lerp(a, b, t) { return a + (b - a) * t; }
    function clamp(v, a, b) { return Math.min(Math.max(v, a), b); }

    // ── Phase table (desktop) ──────────────────────────────────────
    const PHASES_DESKTOP = [
        {
            pStart: 0.00, pEnd: 0.22,
            x0: 0.75, y0: 0.50, x1: 0.75, y1: 0.50,
            r0: 280, r1: 280, rings0: 11, rings1: 11, spd0: 1.0, spd1: 1.0, op0: 1.0, op1: 1.0,
            z: 1, glow: 0.0, float: false
        },
        {
            pStart: 0.22, pEnd: 0.34,
            x0: 0.75, y0: 0.50, x1: 0.18, y1: 0.50,
            r0: 280, r1: 40, rings0: 11, rings1: 5, spd0: 1.0, spd1: 1.8, op0: 1.0, op1: 0.88,
            z: 1, glow: 0.0, float: false, ease: 'cubicInOut'
        },
        {
            pStart: 0.34, pEnd: 0.46,
            x0: 0.18, y0: 0.50, x1: 0.18, y1: 0.50,
            r0: 40, r1: 40, rings0: 5, rings1: 5, spd0: 1.8, spd1: 2.0, op0: 0.88, op1: 0.88,
            z: 1, glow: 0.0, float: true
        },
        {
            pStart: 0.46, pEnd: 0.56,
            x0: 0.18, y0: 0.50, x1: 0.76, y1: 0.50,
            r0: 40, r1: 40, rings0: 5, rings1: 5, spd0: 2.0, spd1: 1.6, op0: 0.88, op1: 0.85,
            z: 1, glow: 0.0, float: false, ease: 'cubicOut'
        },
        {
            pStart: 0.56, pEnd: 0.64,
            x0: 0.76, y0: 0.50, x1: 0.76, y1: 0.50,
            r0: 40, r1: 40, rings0: 5, rings1: 5, spd0: 1.6, spd1: 1.4, op0: 0.85, op1: 0.82,
            z: 1, glow: 0.0, float: false
        },
        {
            pStart: 0.64, pEnd: 0.78,
            x0: 0.76, y0: 0.50, x1: 0.50, y1: 0.50,
            r0: 40, r1: 580, rings0: 5, rings1: 9, spd0: 1.4, spd1: 0.35, op0: 0.82, op1: 0.07,
            z: -1, glow: 0.8, float: false, ease: 'cubicOut'
        },
        {
            pStart: 0.78, pEnd: 1.00,
            x0: 0.50, y0: 0.50, x1: 0.50, y1: 0.50,
            r0: 520, r1: 520, rings0: 9, rings1: 9, spd0: 0.35, spd1: 0.25, op0: 0.07, op1: 0.04,
            z: -1, glow: 0.6, float: false
        },
    ];

    // ── Phase table (mobile) ───────────────────────────────────────
    const PHASES_MOBILE = [
        {
            pStart: 0.00, pEnd: 0.20,
            x0: 0.50, y0: 0.40, x1: 0.50, y1: 0.40,
            r0: 90, r1: 90, rings0: 7, rings1: 7, spd0: 1.0, spd1: 1.0, op0: 0.45, op1: 0.45,
            z: 1, glow: 0.0, float: false
        },
        {
            pStart: 0.20, pEnd: 0.55,
            x0: 0.50, y0: 0.40, x1: 0.70, y1: 0.60,
            r0: 90, r1: 22, rings0: 7, rings1: 5, spd0: 1.0, spd1: 1.8, op0: 0.45, op1: 0.70,
            z: 1, glow: 0.0, float: true
        },
        {
            pStart: 0.55, pEnd: 1.00,
            x0: 0.70, y0: 0.60, x1: 0.50, y1: 0.50,
            r0: 22, r1: 380, rings0: 5, rings1: 7, spd0: 1.8, spd1: 0.3, op0: 0.70, op1: 0.05,
            z: -1, glow: 0.5, float: false
        },
    ];

    const PHASES = isMobile ? PHASES_MOBILE : PHASES_DESKTOP;

    // ── State ─────────────────────────────────────────────────────
    const VT = {
        cx: window.innerWidth * 0.75, cy: window.innerHeight * 0.50,
        baseR: 130, rings: 9, speed: 1.0, opacity: 1.0,
        zIndex: 1, bgGlow: 0.0, float: false,
    };
    const VC = { ...VT };

    // ── Scroll listener (writes VT only) ──────────────────────────
    function onScroll() {
        const VW = window.innerWidth;
        const VH = window.innerHeight;
        const maxScroll = document.body.scrollHeight - VH;
        const p = maxScroll > 0 ? clamp(window.scrollY / maxScroll, 0, 1) : 0;

        let phase = PHASES[0];
        for (const ph of PHASES) {
            if (p >= ph.pStart && p <= ph.pEnd) { phase = ph; break; }
        }

        const raw = clamp(
            (p - phase.pStart) / Math.max(0.001, phase.pEnd - phase.pStart),
            0, 1
        );
        const t = applyEase(raw, phase.ease);

        VT.cx = lerp(phase.x0, phase.x1, t) * VW;
        VT.cy = lerp(phase.y0, phase.y1, t) * VH;
        VT.baseR = lerp(phase.r0, phase.r1, t);
        VT.rings = Math.round(lerp(phase.rings0, phase.rings1, t));
        VT.speed = lerp(phase.spd0, phase.spd1, t);
        VT.opacity = lerp(phase.op0, phase.op1, t);
        VT.zIndex = phase.z;
        VT.bgGlow = phase.glow || 0;
        VT.float = phase.float || false;
    }
    window.addEventListener('scroll', onScroll, { passive: true });

    // Seed VT from the real scroll position at load time, then snap
    // VC to match so the first frame renders at the correct size.
    onScroll();
    Object.assign(VC, VT);

    // ── rAF loop (reads VT, lerps VC, draws) ─────────────────────
    const LF = 0.075;
    let time = 0;

    function tick() {
        requestAnimationFrame(tick);

        VC.cx += (VT.cx - VC.cx) * LF;
        VC.cy += (VT.cy - VC.cy) * LF;
        VC.baseR += (VT.baseR - VC.baseR) * LF;
        VC.speed += (VT.speed - VC.speed) * LF;
        VC.opacity += (VT.opacity - VC.opacity) * LF;
        VC.rings = VT.rings;

        const floatY = VT.float ? Math.sin(time * 1.85) * 9 : 0;

        ctx.clearRect(0, 0, canvas.width, canvas.height);
        drawVortex(VC.cx, VC.cy + floatY, VC.baseR, VC.rings, VC.speed, VC.opacity, time);

        wrapper.style.zIndex = String(VT.zIndex);
        if (bgGlow) bgGlow.style.opacity = VT.bgGlow.toFixed(2);

        time += 0.013;
    }

    tick();
})();





(function () {
    // Text patterns that should go to /signin
    const SIGNIN_PATTERNS = [/^sign\s?in$/i, /^log\s?in$/i];

    // Text patterns that signal a CTA → /signup
    const SIGNUP_PATTERNS = [
        /start\s*free/i, /free\s*trial/i, /get\s*(your\s*)?api\s*key/i,
        /get\s*started/i, /try\s*(it\s*)?free/i, /book\s*(a\s*)?demo/i,
        /request\s*demo/i, /create\s*account/i, /sign\s*up/i,
        /join\s*(the\s*)?waitlist/i, /start\s*now/i, /apply\s*now/i,
    ];

    function route(el) {
        const text = (el.textContent || '').trim();
        if (SIGNIN_PATTERNS.some(r => r.test(text))) {
            window.location.href = '/signin';
            return true;
        }
        if (SIGNUP_PATTERNS.some(r => r.test(text))) {
            window.location.href = '/signup';
            return true;
        }
        return false;
    }

    // ── Wire existing buttons/links ────────────────────────────────────────
    function wireAll() {
        // Buttons (including <button> and .btn-* classes)
        document.querySelectorAll(
            'button, .cta-primary, .cta-secondary, .nav-cta, ' +
            '.price-cta, [class*="btn"], [class*="cta"]'
        ).forEach(el => {
            if (el._nhRouted) return;        // don't double-bind
            el._nhRouted = true;
            el.addEventListener('click', function (e) {
                // Don't hijack explicit hrefs that already point somewhere
                if (el.tagName === 'A') {
                    const h = el.getAttribute('href') || '';
                    if (h && h !== '#' && !h.startsWith('javascript')) return;
                }
                if (route(el)) e.preventDefault();
            });
        });

        // Also fix plain <a> tags whose href is '#' or empty
        document.querySelectorAll('a[href="#"], a:not([href])').forEach(el => {
            if (el._nhRouted) return;
            el._nhRouted = true;
            el.addEventListener('click', function (e) {
                if (route(el)) e.preventDefault();
            });
        });
    }

    // Run after DOM is ready, then again after 500 ms for animated content
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', wireAll);
    } else {
        wireAll();
    }
    setTimeout(wireAll, 600);

    // ── Event delegation fallback on document ──────────────────────────────
    document.addEventListener('click', function (e) {
        const el = e.target.closest(
            'button, .cta-primary, .nav-cta, .price-cta, [class*="cta"]'
        );
        if (!el) return;
        if (el.tagName === 'A') {
            const h = el.getAttribute('href') || '';
            if (h && h !== '#' && !h.startsWith('javascript')) return;
        }
        if (route(el)) e.preventDefault();
    }, true);  // capture phase so it fires before onclick=""
})();
