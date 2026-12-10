(function () {
    'use strict';

    // Completely ignore the login portal to avoid triggering bot detection
    if (window.location.hostname.includes('login.gitam.edu')) {
        return;
    }

    function isHomePage() {
        const p = window.location.pathname.toLowerCase();
        return p === '/' || p.startsWith('/home');
    }

    // Apply zero-blink guard at document_start before first paint on /Home
    let homeGuardTimer = null;
    let homePollTimer = null;

    function armHomeGuard() {
        if (!isHomePage()) {
            document.documentElement.classList.remove('gitam-home-init');
            return;
        }
        document.documentElement.classList.add('gitam-home-init');
        if (homeGuardTimer) clearTimeout(homeGuardTimer);
        homeGuardTimer = setTimeout(() => {
            document.documentElement.classList.remove('gitam-home-init');
        }, 6000);
    }

    armHomeGuard();

    // Apply saved theme early
    if (localStorage.getItem('gitam_custom_theme') === 'dark') {
        document.documentElement.classList.add('gitam-dark');
    }

    function initExtension() {
        if (!document.body) return;

        // ========================================================
        // 1. AUTO-KILL PHISHING / ANNOUNCEMENT POPUPS ON LOAD
        //    (Zero-blink on /Home & bfcache back-navigation;
        //     never blocks user-clicked options or scrolling)
        // ========================================================
        function restorePageScrollIfNoModal() {
            if (!document.body) return;
            const hasVisibleModal = Array.from(document.querySelectorAll('.modal.show, .modal.in, .swal2-container'))
                .some(el => el.offsetParent !== null && getComputedStyle(el).display !== 'none');

            if (!hasVisibleModal) {
                document.body.classList.remove('modal-open', 'swal2-shown', 'swal2-height-auto');
                document.documentElement.classList.remove('swal2-shown', 'swal2-height-auto');
                if (document.body.style.overflow === 'hidden') {
                    document.body.style.overflow = '';
                }
                if (document.body.style.paddingRight) {
                    document.body.style.paddingRight = '';
                }
                if (document.documentElement.style.overflow === 'hidden') {
                    document.documentElement.style.overflow = '';
                }
                document.querySelectorAll('.modal-backdrop').forEach(el => el.remove());
            }
        }

        function dismissPopupElement(el) {
            if (!el || el.dataset.gitamDismissed === '1') return false;
            el.dataset.gitamDismissed = '1';

            const closeBtn = el.querySelector(
                '.close, [data-dismiss="modal"], [data-bs-dismiss="modal"], .btn-close, .swal2-close, .swal2-cancel'
            );
            if (closeBtn) {
                try { closeBtn.click(); } catch (_) {}
            }

            el.classList.remove('show', 'in');
            el.style.setProperty('display', 'none', 'important');
            el.setAttribute('aria-hidden', 'true');
            return true;
        }

        function killAnnoyingPopups(forceAll = false) {
            let dismissedAny = false;
            const selector = (forceAll || isHomePage())
                ? '.modal.show, .modal.in, .modal[style*="display: block"], #announcementModal, #notificationModal, .swal2-container, .fancybox-overlay'
                : '#announcementModal, #notificationModal';

            document.querySelectorAll(selector).forEach(el => {
                if (dismissPopupElement(el)) dismissedAny = true;
            });

            if (dismissedAny || forceAll) {
                restorePageScrollIfNoModal();
                setTimeout(restorePageScrollIfNoModal, 150);
                setTimeout(restorePageScrollIfNoModal, 450);
            }
        }

        function startPopupSweep() {
            armHomeGuard();
            killAnnoyingPopups(false);
            if (homePollTimer) clearInterval(homePollTimer);
            homePollTimer = setInterval(() => killAnnoyingPopups(false), 300);
            setTimeout(() => {
                if (homePollTimer) {
                    clearInterval(homePollTimer);
                    homePollTimer = null;
                }
            }, 6000);
        }

        startPopupSweep();

        // Re-run when returning to the dashboard via Back/Forward cache, SPA pushState, or popstate
        window.addEventListener('pageshow', startPopupSweep);
        window.addEventListener('popstate', startPopupSweep);
        window.addEventListener('hashchange', startPopupSweep);

        const origPushState = history.pushState;
        history.pushState = function () {
            const ret = origPushState.apply(this, arguments);
            startPopupSweep();
            return ret;
        };
        const origReplaceState = history.replaceState;
        history.replaceState = function () {
            const ret = origReplaceState.apply(this, arguments);
            startPopupSweep();
            return ret;
        };

        // Only lift the CSS modal guard early if the user explicitly clicks a modal trigger;
        // if clicking a Dashboard/Home link, re-arm the guard for in-page AJAX reloads
        document.addEventListener('pointerdown', (e) => {
            if (!e.target || e.target.closest('#gitam-cli-window')) return;
            if (e.target.closest('[data-toggle="modal"], [data-bs-toggle="modal"]')) {
                document.documentElement.classList.remove('gitam-home-init');
                if (homePollTimer) {
                    clearInterval(homePollTimer);
                    homePollTimer = null;
                }
                return;
            }
            const navTarget = e.target.closest('a, button, .nav-link, .menu-item');
            if (navTarget && (/home|dashboard/i.test(navTarget.textContent || '') || /\/home/i.test(navTarget.getAttribute('href') || ''))) {
                setTimeout(startPopupSweep, 50);
            }
        }, { capture: true, passive: true });

        // Only inject the floating CLI overlay in the top-level window
        if (window.self !== window.top) return;

        // ========================================================
        // 2. CREATE IN-PAGE TERMINAL OVERLAY & LAUNCHER BUTTON
        // ========================================================
        if (document.getElementById('gitam-cli-window')) return;

        const btn = document.createElement('button');
        btn.id = 'gitam-cli-btn';
        btn.type = 'button';
        btn.title = 'Open GStudent Terminal (Ctrl+` or Alt+G)';
        btn.setAttribute('aria-label', 'Open GStudent Terminal');
        document.body.appendChild(btn);

        const term = document.createElement('div');
        term.id = 'gitam-cli-window';
        term.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #30363d; padding-bottom:8px; margin-bottom:8px;">
                <span style="color:#58a6ff; font-weight:bold; font-size:13px;">⚡ GStudent CLI</span>
                <span id="gitam-cli-close" style="color:#8b949e; cursor:pointer; font-size:16px; font-weight:bold; padding:0 4px;">✕</span>
            </div>
            <div id="gitam-cli-chips">
                <button type="button" class="gitam-cli-chip" data-cmd="help">help</button>
                <button type="button" class="gitam-cli-chip" data-cmd="dark">dark</button>
                <button type="button" class="gitam-cli-chip" data-cmd="light">light</button>
                <button type="button" class="gitam-cli-chip" data-cmd="edit">edit</button>
                <button type="button" class="gitam-cli-chip" data-cmd="kill-popup">kill-popup</button>
                <button type="button" class="gitam-cli-chip" data-cmd="clear">clear</button>
            </div>
            <div id="gitam-cli-logs">
                <div style="color:#8b949e;">Type <b style="color:#58a6ff;">help</b> or click a button above. Toggle with <b>⚡ CLI</b>, <b>Ctrl+\`</b>, or <b>Alt+G</b>.</div>
            </div>
            <input id="gitam-cli-input" type="text" placeholder="Type a command (e.g. help, dark, reg Sharma, submit AI)..." autocomplete="off" />
        `;
        document.body.appendChild(term);

        const input = document.getElementById('gitam-cli-input');
        const logs = document.getElementById('gitam-cli-logs');
        const closeBtn = document.getElementById('gitam-cli-close');

        function toggleTerminal() {
            const isHidden = term.style.display === 'none' || !term.style.display;
            term.style.display = isHidden ? 'block' : 'none';
            if (isHidden) input.focus();
        }

        btn.onclick = toggleTerminal;
        closeBtn.onclick = () => {
            term.style.display = 'none';
        };

        function log(msg, color = '#c9d1d9') {
            const line = document.createElement('div');
            line.style.color = color;
            line.innerHTML = `&gt; ${msg}`;
            logs.appendChild(line);
            logs.scrollTop = logs.scrollHeight;
            return line;
        }

        // ========================================================
        // 3. IN-PAGE CLI COMMANDS
        // ========================================================
        const commands = {
            help: () => {
                log("<b>In-Page Commands:</b>", "#79c0ff");
                log("<b>dark / light</b> : Toggle dark mode", "#c9d1d9");
                log("<b>edit</b> : Click &amp; edit any text live on screen", "#c9d1d9");
                log("<b>hide &lt;selector&gt;</b> / <b>show &lt;selector&gt;</b> : Hide or restore elements", "#c9d1d9");
                log("<b>reg &lt;name1, name2&gt;</b> : Auto-select faculty in dropdowns/radios", "#c9d1d9");
                log("<b>submit &lt;name&gt;</b> : Find assignment &amp; open file upload", "#c9d1d9");
                log("<b>kill-popup</b> : Dismiss popups &amp; restore scroll", "#c9d1d9");
                log("<b>clear</b> : Clear terminal logs", "#c9d1d9");
            },

            dark: () => {
                document.documentElement.classList.add('gitam-dark');
                localStorage.setItem('gitam_custom_theme', 'dark');
                log("Dark mode enabled &amp; saved.", "#56d364");
            },

            light: () => {
                document.documentElement.classList.remove('gitam-dark');
                localStorage.setItem('gitam_custom_theme', 'light');
                log("Default light theme restored &amp; saved.", "#56d364");
            },

            edit: () => {
                document.designMode = document.designMode === 'on' ? 'off' : 'on';
                log(`Live on-screen text edit is now: <b>${document.designMode}</b>`, "#79c0ff");
            },

            hide: (selector) => {
                if (!selector) return log("Usage: hide &lt;css_selector&gt;", "#ff7b72");
                try {
                    const targets = document.querySelectorAll(selector);
                    if (targets.length > 0) {
                        targets.forEach(el => { el.style.display = 'none'; });
                        log(`Hidden ${targets.length} element(s): ${selector}`, "#56d364");
                    } else {
                        log(`Element '${selector}' not found.`, "#e3b341");
                    }
                } catch (err) {
                    log(`Invalid CSS selector: ${selector}`, "#ff7b72");
                }
            },

            show: (selector) => {
                if (!selector) return log("Usage: show &lt;css_selector&gt;", "#ff7b72");
                try {
                    const targets = document.querySelectorAll(selector);
                    if (targets.length > 0) {
                        targets.forEach(el => { el.style.display = ''; });
                        log(`Restored ${targets.length} element(s): ${selector}`, "#56d364");
                    } else {
                        log(`Element '${selector}' not found.`, "#e3b341");
                    }
                } catch (err) {
                    log(`Invalid CSS selector: ${selector}`, "#ff7b72");
                }
            },

            reg: (rawNames) => {
                if (!rawNames) return log("Usage: reg &lt;Faculty Name1, Name2&gt;", "#ff7b72");
                const names = rawNames.split(',').map(s => s.trim().toLowerCase()).filter(Boolean);
                let count = 0;

                names.forEach(target => {
                    document.querySelectorAll('select option').forEach(opt => {
                        if (opt.text.toLowerCase().includes(target)) {
                            const sel = opt.parentElement;
                            sel.value = opt.value;
                            sel.dispatchEvent(new Event('input', { bubbles: true }));
                            sel.dispatchEvent(new Event('change', { bubbles: true }));
                            log(`Selected in dropdown: <b>${opt.text.trim()}</b>`, "#56d364");
                            count++;
                        }
                    });

                    // Match innermost rows/labels containing a radio or checkbox
                    document.querySelectorAll('tr, .faculty-item, label').forEach(row => {
                        if (row.querySelector('tr')) return; // skip outer layout tables
                        const inputEl = row.querySelector('input[type="radio"], input[type="checkbox"]');
                        if (inputEl && row.textContent.toLowerCase().includes(target)) {
                            inputEl.click();
                            inputEl.checked = true;
                            inputEl.dispatchEvent(new Event('change', { bubbles: true }));
                            row.style.background = 'rgba(46, 160, 67, 0.25)';
                            log(`Selected faculty row: <b>${target}</b>`, "#56d364");
                            count++;
                        }
                    });
                });

                if (count === 0) log(`No matching faculty found for: '${rawNames}'.`, "#e3b341");
            },

            submit: (keyword) => {
                if (!keyword) return log("Usage: submit &lt;Assignment Keyword&gt;", "#ff7b72");
                const target = keyword.toLowerCase();
                let found = false;

                document.querySelectorAll('tr, .assignment-item, .card').forEach(row => {
                    if (row.querySelector('tr')) return;
                    if (row.textContent.toLowerCase().includes(target)) {
                        const btnEl = Array.from(row.querySelectorAll('button, a, input[type="button"], input[type="submit"]'))
                            .find(b => /submit|upload|view|open/i.test(b.textContent || b.value || ''));
                        if (btnEl) {
                            found = true;
                            row.scrollIntoView({ behavior: 'smooth', block: 'center' });
                            row.style.outline = '2px solid #58a6ff';
                            log(`Opening assignment: "${keyword}"...`, "#56d364");
                            btnEl.click();
                        }
                    }
                });

                const fileInput = document.querySelector('input[type="file"]');
                if (fileInput) {
                    fileInput.click();
                    log("Opened file upload dialog.", "#56d364");
                } else if (found) {
                    const line = log("Assignment opened. Click here once form loads: ", "#79c0ff");
                    const pickBtn = document.createElement('button');
                    pickBtn.type = 'button';
                    pickBtn.className = 'gitam-cli-chip';
                    pickBtn.textContent = '📁 Choose File';
                    pickBtn.onclick = () => {
                        const fi = document.querySelector('input[type="file"]');
                        if (fi) fi.click();
                        else log("No file upload input on this screen yet.", "#e3b341");
                    };
                    line.appendChild(pickBtn);
                } else {
                    log(`Assignment "${keyword}" not found on current page.`, "#ff7b72");
                }
            },

            "kill-popup": () => {
                killAnnoyingPopups(true);
                log("Popup purge executed &amp; page scroll restored.", "#56d364");
            },

            clear: () => {
                logs.innerHTML = '';
            }
        };

        function runCommand(raw) {
            if (!raw) return;
            log(raw, '#ffffff');
            const spaceIdx = raw.indexOf(' ');
            const cmd = (spaceIdx === -1 ? raw : raw.slice(0, spaceIdx)).toLowerCase();
            const args = spaceIdx === -1 ? '' : raw.slice(spaceIdx + 1).trim();

            if (commands[cmd]) {
                commands[cmd](args);
            } else {
                log(`Unknown command: '${cmd}'. Type 'help' for options.`, '#ff7b72');
            }
        }

        // Quick-action chips
        term.querySelectorAll('.gitam-cli-chip[data-cmd]').forEach(chip => {
            chip.addEventListener('click', () => {
                runCommand(chip.getAttribute('data-cmd'));
                input.focus();
            });
        });

        // Input listener
        input.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                const raw = input.value.trim();
                input.value = '';
                runCommand(raw);
            }
        });

        // ========================================================
        // 4. HOTKEY: Ctrl + ` (Backtick), Alt + G, or Esc
        // ========================================================
        window.addEventListener('keydown', (e) => {
            if ((e.ctrlKey && (e.key === '`' || e.code === 'Backquote')) || (e.altKey && e.key.toLowerCase() === 'g')) {
                e.preventDefault();
                toggleTerminal();
            } else if (e.key === 'Escape' && term.style.display === 'block') {
                term.style.display = 'none';
            }
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initExtension);
    } else {
        initExtension();
    }
})();
