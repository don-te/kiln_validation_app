"""
🇧🇩 Bangladesh Review: a self-contained copy of the ✍️ Validate flow, scoped to Bangladesh kilns.

- Locations: prediction-file kilns inside bangladesh.geojson, plus any kiln already in the review results.
- Division dropdown (All Bangladesh / 8 divisions) instead of the region selector.
- Results go to their own file, BD_RESULTS (default: bangladesh_review_results.json next to app.py).
  On first use that file is seeded with the existing Bangladesh entries from the main results file.
  The main temporal_validation_results.json is never written from here.
- Every session-state key is prefixed `bd_`, so this section never disturbs the Validate section's place.

app.py passes its shared helpers in a `ctx` dict (importing app.py from here would re-run the whole script).
Set the env var BD_REVIEW_RESULTS to point the section at another results file (used for testing).
"""

import fcntl
import json
import os
import random
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

BD_RESULTS = Path(os.environ.get(
    "BD_REVIEW_RESULTS", Path(__file__).resolve().parent / "bangladesh_review_results.json"))

SECTION = "🇧🇩 Bangladesh Review"
COUNTRY_FILE = "bangladesh.geojson"
ALL_BD = "🇧🇩 All Bangladesh"
DIVISIONS = {  # label -> geojson in the shared regions/shapes folder
    "Barisal": "barisal.geojson", "Chittagong": "chittagong.geojson", "Dhaka": "dhaka.geojson",
    "Khulna": "khulna.geojson", "Mymensingh": "mymensingh.geojson", "Rajshahi": "rajshahi.geojson",
    "Rangpur": "rangpur.geojson", "Sylhet": "sylhet.geojson",
}
QUEUES = ["⚡ Only Unvalidated", "⚠ Needs Review", "✅ Validated", "🌐 All Locations"]
VIEWS = ["✍️ Review kilns", "🗺️ Lifecycle map"]


# =============================================================================
# RESULTS FILE (own copy of load/save, same locking as app.py)
# =============================================================================
@st.cache_data(show_spinner=False, max_entries=4)
def _load_bd_cached(path_str, mtime):
    """Parse the review results only when the file actually changed (mtime keyed)."""
    try:
        with open(path_str, 'r') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH)
            data = json.load(f)
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            return data
    except Exception:
        return {'validated': {}}


def load_bd_results():
    if BD_RESULTS.exists():
        return _load_bd_cached(str(BD_RESULTS), BD_RESULTS.stat().st_mtime)
    return {'validated': {}}


def save_bd_result(entry, loc):
    """Save one entry into BD_RESULTS with an exclusive lock (multi-user safe)."""
    try:
        if BD_RESULTS.exists():
            with open(BD_RESULTS, 'r+') as f:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
                try:
                    data = json.load(f)
                except Exception:
                    data = {'validated': {}}
                data.setdefault('validated', {})[loc] = entry
                f.seek(0)
                f.truncate()
                json.dump(data, f, indent=2, default=str)
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        else:
            with open(BD_RESULTS, 'w') as f:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
                json.dump({'validated': {loc: entry}}, f, indent=2, default=str)
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return True
    except Exception as e:
        st.error(f"Save error: {e}")
        return False


def seed_bd_results(main_validated, bd_locs):
    """First use only: copy the existing Bangladesh entries from the main results into BD_RESULTS.
    'x' mode + lock: if two users open the section at once, only one creates the file."""
    if BD_RESULTS.exists():
        return 0
    seed = {l: main_validated[l] for l in bd_locs if l in main_validated}
    try:
        with open(BD_RESULTS, 'x') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            json.dump({'validated': seed}, f, indent=2, default=str)
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return len(seed)
    except FileExistsError:
        return 0


def _queue_jump(target):
    """Switch queue from a button: applied at the top of the next run, before the selectbox exists."""
    st.session_state._bd_queue_next = target
    st.session_state.bd_idx = 0
    st.rerun()


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================
def render_bangladesh_review(ctx):
    df = ctx['df']
    YEARS, TYPES = ctx['YEARS'], ctx['TYPES']
    REVIEW_WINDOW, PENDING_QUEUES = ctx['REVIEW_WINDOW'], ctx['PENDING_QUEUES']
    filter_by_region, find_images = ctx['filter_by_region'], ctx['find_images']
    load_image_bytes, fmt_year = ctx['load_image_bytes'], ctx['fmt_year']
    get_default_year, get_default_type = ctx['get_default_year'], ctx['get_default_type']
    region_dir = Path(ctx['REGION_DIR'])

    # --- Bangladesh location set (+ one-time seed of the results file) ---
    bd_from_pred = filter_by_region(COUNTRY_FILE, tuple(ctx['all_locations']))
    seeded = seed_bd_results(ctx['main_results'], bd_from_pred)
    if seeded:
        st.toast(f"🇧🇩 Review file created with {seeded:,} existing Bangladesh validations", icon="✅")
    validated = load_bd_results().get('validated', {})
    known = set(bd_from_pred)
    bd_all = list(bd_from_pred) + sorted(l for l in validated if l not in known)

    divisions = {ALL_BD: None, **{k: v for k, v in DIVISIONS.items() if (region_dir / v).exists()}}

    # =========================================================================
    # VIEW TOGGLE: ✍️ Review (validation flow) | 🗺️ World View (lifecycle map)
    # =========================================================================
    if 'bd_view' not in st.session_state:
        st.session_state.bd_view = st.session_state.get('_keep_bd_view', VIEWS[0])
    if st.session_state.bd_view not in VIEWS:  # e.g. a value saved under older option labels
        st.session_state.bd_view = VIEWS[0]
    with st.sidebar:
        view = st.radio("**🇧🇩 Bangladesh view**", VIEWS, key="bd_view", horizontal=True,
                        help="Review kilns one by one, or see the year-by-year lifecycle map of Bangladesh")
    st.session_state._keep_bd_view = view
    if view == VIEWS[1]:
        from bd_world_view import render_bd_world_view
        st.markdown("#### 🇧🇩 Bangladesh lifecycle map")
        render_bd_world_view(validated, bd_all, df, region_dir, divisions, filter_by_region,
                             st.session_state.get('_keep_bd_division', ALL_BD), BD_RESULTS)
        bd_validated = {l: validated[l] for l in bd_all if l in validated}
        _render_sidebar_progress(ctx, df, validated, bd_all, bd_validated, bd_all, ALL_BD)
        return

    # =========================================================================
    # DIVISION & QUEUE SELECTOR (sidebar top)
    # =========================================================================
    # Widget state is dropped while another section is shown; restore it from shadow keys,
    # and apply queue jumps requested by buttons *before* the widget exists (avoids
    # StreamlitWidgetAlreadyInstantiatedError).
    nxt = st.session_state.pop('_bd_queue_next', None)
    if nxt in QUEUES:
        st.session_state.bd_queue_filter = nxt
    for k, default in (('bd_division', ALL_BD), ('bd_queue_filter', QUEUES[0])):
        if k not in st.session_state:
            st.session_state[k] = st.session_state.get(f'_keep_{k}', default)
    if st.session_state.bd_division not in divisions:
        st.session_state.bd_division = ALL_BD
    with st.sidebar:
        division = st.selectbox("📍 Division", list(divisions.keys()), key="bd_division",
                                help="Only Bangladesh kilns inside the selected division are shown")
        queue_filter = st.selectbox("🎯 Queue Filter", QUEUES, key="bd_queue_filter",
                                    help="Filter the queue so you only iterate through the points you need")
    st.session_state._keep_bd_division = division
    st.session_state._keep_bd_queue_filter = queue_filter

    if st.session_state.get('bd_active_division') != division or 'bd_region_locations' not in st.session_state:
        st.session_state.bd_active_division = division
        fname = divisions[division]
        st.session_state.bd_region_locations = bd_all if fname is None else filter_by_region(fname, tuple(bd_all))
        st.session_state.bd_idx = 0
        st.session_state.bd_recent_submits = []
    st.session_state.setdefault('bd_idx', 0)

    region_locs = st.session_state.bd_region_locations
    if not region_locs:
        st.warning(f"No kiln locations found inside **{division}**. Choose another division.")
        st.stop()

    # Reset index when filter changes
    if st.session_state.get('bd_prev_queue_filter') != queue_filter:
        st.session_state.bd_prev_queue_filter = queue_filter
        st.session_state.bd_idx = 0
        st.session_state.bd_recent_submits = []

    # Division-scoped validation stats
    region_validated = {l: validated[l] for l in region_locs if l in validated}
    region_doubt_count = sum(1 for e in region_validated.values() if e.get('needs_expert_review', False))

    # Active queue (recent submits stay in place until they leave the window)
    pending = st.session_state.setdefault('bd_recent_submits', [])
    pending_set = set(pending)
    if queue_filter == "⚡ Only Unvalidated":
        locs = [l for l in region_locs if l not in validated or l in pending_set]
    elif queue_filter == "⚠ Needs Review":
        locs = [l for l in region_locs if (l in validated and validated[l].get('needs_expert_review', False))
                or l in pending_set]
    elif queue_filter == "✅ Validated":
        locs = [l for l in region_locs if l in validated]
    else:  # "🌐 All Locations"
        locs = region_locs

    if not locs:
        if queue_filter == "⚡ Only Unvalidated":
            st.success(f"🎉 **All {len(region_locs):,} kilns in {division} have been validated!**")
            st.caption(f"{SECTION} · new Bangladesh kilns appear here automatically once they are added.")
            col_a, col_b = st.columns(2)
            with col_a:
                if region_doubt_count > 0:
                    if st.button(f"Review {region_doubt_count} Doubtful Kilns ⚠", width="stretch"):
                        _queue_jump("⚠ Needs Review")
            with col_b:
                if st.button("View Validated Kilns ✓", width="stretch"):
                    _queue_jump("✅ Validated")
        elif queue_filter == "⚠ Needs Review":
            st.info(f"✨ No kilns currently flagged for review in **{division}**.")
            if st.button("Switch to Unvalidated Queue", width="stretch"):
                _queue_jump("⚡ Only Unvalidated")
        elif queue_filter == "✅ Validated":
            st.info(f"⚪ No kilns validated yet in **{division}**.")
            if st.button("Start Validating", width="stretch"):
                _queue_jump("⚡ Only Unvalidated")
        _render_sidebar_progress(ctx, df, validated, bd_all, region_validated, region_locs, division)
        st.stop()

    # After a submit, jump to the intended location by name (the list may have shifted)
    goto_loc = st.session_state.pop('bd_goto_loc', None)
    if goto_loc in locs:
        st.session_state.bd_idx = locs.index(goto_loc)
    if st.session_state.bd_idx >= len(locs):
        st.session_state.bd_idx = max(0, len(locs) - 1)

    # =========================================================================
    # CURRENT LOCATION DATA
    # =========================================================================
    loc = locs[st.session_state.bd_idx]
    lat, lon = map(float, loc.split('_'))
    images = find_images(loc)
    pred = df[df['lat_lon'] == loc].iloc[0] if loc in df['lat_lon'].values else None

    # Defaults - prefer validated values, fallback to model predictions (same as Validate)
    if loc in validated:
        prev_val = validated[loc]
        default_presence = prev_val.get('presence', True)
        default_appear = get_default_year(prev_val.get('appearance_year'))
        default_type = get_default_type(prev_val.get('kiln_type', 'FCBK'))
        default_trans = get_default_year(prev_val.get('transition_year'))
        default_demolished = prev_val.get('demolished', False)
        default_demo_year = get_default_year(prev_val.get('demolished_year'))
        default_notes = prev_val.get('notes', '')
        model_note = pred.get('monitoring_note_one_line', '') if pred is not None else ''
    elif pred is not None:
        default_presence = bool(pred.get('presence', True))
        default_appear = get_default_year(pred.get('appearance_year'))
        default_type = get_default_type(pred.get('appearance_type'))
        default_trans = get_default_year(pred.get('type_transition_year_after'))
        default_demolished = bool(pred.get('demolished', False))
        default_demo_year = get_default_year(pred.get('demolished_year'))
        default_notes = ''
        model_note = pred.get('monitoring_note_one_line', '')
    else:
        default_presence, default_appear, default_type = True, 2014, "FCBK"
        default_trans, default_demolished, default_demo_year = None, False, None
        default_notes = ''
        model_note = ''
    if not isinstance(model_note, str):
        model_note = ''

    # Per-location widget keys - reset when navigating to a new location
    loc_key = f"bd_k_{loc}"
    if st.session_state.get('bd_prev_loc') != loc or f"{loc_key}_init" not in st.session_state:
        st.session_state.bd_prev_loc = loc
        st.session_state[f"{loc_key}_presence"] = default_presence
        st.session_state[f"{loc_key}_appear"] = default_appear
        st.session_state[f"{loc_key}_type"] = default_type
        st.session_state[f"{loc_key}_trans"] = default_trans if default_trans else "None"
        st.session_state[f"{loc_key}_demo"] = default_demo_year if (default_demolished and default_demo_year) else "No"
        st.session_state[f"{loc_key}_correct"] = "✓"
        st.session_state[f"{loc_key}_notes"] = default_notes
        st.session_state[f"{loc_key}_init"] = True

    # =========================================================================
    # HEADER: location + status + navigation
    # =========================================================================
    h1, h2, h3, h4 = st.columns([2.6, 2.2, 1.6, 0.8])
    with h1:
        st.markdown(f"#### 🇧🇩 `{loc}`")
    with h2:
        if loc in pending_set and loc in validated:
            left = (REVIEW_WINDOW - 1) - (len(pending) - 1 - pending.index(loc))
            st.markdown(f"✏️ **Submitted — still editable** · leaves queue in {left} submit{'s' if left != 1 else ''}")
        elif loc in validated:
            prev = validated[loc]
            if prev.get('needs_expert_review', False):
                st.markdown(f"🔴 **Needs review** — {prev.get('validator', '?')} · {str(prev.get('timestamp', '?'))[:10]}")
            else:
                st.markdown(f"✅ **Validated** — {prev.get('validator', '?')} · {str(prev.get('timestamp', '?'))[:10]}")
        else:
            st.markdown("⚪ **Unvalidated** — defaults are model predictions")
    with h3:
        pos = (f"Unval {st.session_state.bd_idx + 1} / {len(locs)}" if queue_filter == "⚡ Only Unvalidated"
               else f"{st.session_state.bd_idx + 1} / {len(locs)}")
        sub = division if queue_filter == "⚡ Only Unvalidated" else f"{division} ({queue_filter})"
        st.markdown(f"**{pos}** · ✓ {len(region_validated)} / {len(region_locs)}"
                    f"<br><span style='font-size:0.75rem;color:#999'>{SECTION} · {sub}</span>",
                    unsafe_allow_html=True)
    with h4:
        if st.button("Logout", width="stretch"):
            st.session_state.validator = None
            st.rerun()

    n1, n2, n3, n4, n5, n6 = st.columns([1, 1, 1.6, 1, 1.4, 1.1])
    with n1:
        if st.button("◀ Prev", width="stretch", help="Shortcut: A") and st.session_state.bd_idx > 0:
            st.session_state.bd_idx -= 1
            st.rerun()
    with n2:
        if st.button("Next ▶", width="stretch", help="Shortcut: D") and st.session_state.bd_idx < len(locs) - 1:
            st.session_state.bd_idx += 1
            st.rerun()
    with n3:
        new_idx = st.number_input("Go to", 1, len(locs), st.session_state.bd_idx + 1, label_visibility="collapsed")
        if new_idx - 1 != st.session_state.bd_idx:
            st.session_state.bd_idx = new_idx - 1
            st.rerun()
    with n4:
        if st.button("Random", width="stretch", help="Shortcut: R"):
            st.session_state.bd_idx = random.randint(0, len(locs) - 1)
            st.rerun()
    with n5:
        if queue_filter == "⚡ Only Unvalidated":
            if st.button("Shuffle 🔀", width="stretch", help="Jump to random unvalidated item"):
                st.session_state.bd_idx = random.randint(0, len(locs) - 1)
                st.rerun()
        else:
            if st.button("Unvalidated ⏭", width="stretch", help="Jump to next unvalidated · Shortcut: U"):
                for i in range(st.session_state.bd_idx + 1, len(locs)):
                    if locs[i] not in validated:
                        st.session_state.bd_idx = i
                        st.rerun()
                        break
    with n6:
        if st.button("Review ⚠", width="stretch", help="Jump to first item flagged for expert review"):
            for i in range(len(locs)):
                if locs[i] in validated and validated[locs[i]].get('needs_expert_review', False):
                    st.session_state.bd_idx = i
                    st.rerun()
                    break

    st.progress(len(region_validated) / len(region_locs) if region_locs else 0)

    # =========================================================================
    # IMAGES
    # =========================================================================
    def location_status_html():
        if loc in validated:
            entry = validated[loc]
            name = entry.get('validator', '?')
            date = str(entry.get('timestamp', ''))[:10]
            if entry.get('needs_expert_review', False):
                icon, label, color = "⚠", f"Doubt ({name})", "#b45309"
            else:
                icon, label, color = "✓", f"Validated ({name})", "#15803d"
            sub_txt = date
        else:
            icon, label, color = "○", "Pending", "#999"
            sub_txt = "not validated yet"
        return (f"<div style='font-size:0.85rem;line-height:1.6;padding:0.4rem 0.7rem;"
                f"border-left:3px solid {color};margin-top:0.5rem'>"
                f"<span style='color:{color};font-weight:600'>{icon} {label}</span><br>"
                f"<span style='color:#999;font-size:0.75rem'>{sub_txt}</span></div>")

    if images:
        years_list = sorted(images.keys())
        rows = [years_list[i:i + 7] for i in range(0, len(years_list), 7)]
        for r, row in enumerate(rows):
            pad = 7 - len(row)
            is_last = r == len(rows) - 1
            cols = st.columns([1] * len(row) + [pad]) if (is_last and pad > 0) else st.columns(7)
            for j, y in enumerate(row):
                cols[j].image(load_image_bytes(images[y]), caption=str(y), width="stretch")
            if is_last and pad > 0:
                cols[-1].markdown(location_status_html(), unsafe_allow_html=True)
    else:
        st.warning("No images found")

    st.markdown("---")

    # =========================================================================
    # ANNOTATION CONTROLS - fragment: no image re-render
    # =========================================================================
    @st.fragment
    def validation_controls():
        with st.container(border=True):
            c1, c2, c3 = st.columns([1.1, 1.9, 4.5])
            with c1:
                st.segmented_control("**Present?** · :gray[Y/N]", [True, False],
                                     format_func=lambda v: "✓ Yes" if v else "✗ No",
                                     key=f"{loc_key}_presence")
            with c2:
                st.segmented_control("**Kiln Type** · :gray[1-4]", TYPES, key=f"{loc_key}_type")
            with c3:
                st.segmented_control("**Appearance Year**", YEARS,
                                     format_func=fmt_year, key=f"{loc_key}_appear")
            c1, c2 = st.columns(2)
            with c1:
                st.segmented_control("**Transition Year**", ["None"] + YEARS,
                                     format_func=fmt_year, key=f"{loc_key}_trans")
            with c2:
                st.segmented_control("**Demolished Year**", ["No"] + YEARS,
                                     format_func=fmt_year, key=f"{loc_key}_demo")

        c1, c2, c3, c4, c5 = st.columns([1.4, 3, 1.1, 1.1, 1.1])
        with c1:
            st.segmented_control("Model prediction OK?", ["✓", "~", "✗"],
                                 key=f"{loc_key}_correct", label_visibility="collapsed",
                                 help="Was the model prediction correct? ✓ yes · ~ partially · ✗ no")
        with c2:
            st.text_input("Notes", key=f"{loc_key}_notes",
                          label_visibility="collapsed", placeholder="Notes (optional)...")

        def build_entry(needs_review):
            trans = st.session_state[f"{loc_key}_trans"]
            demo = st.session_state[f"{loc_key}_demo"]
            presence = st.session_state[f"{loc_key}_presence"]
            return {
                'lat': lat, 'lon': lon,
                'validator': st.session_state.validator,
                'presence': bool(presence) if presence is not None else None,
                'appearance_year': st.session_state[f"{loc_key}_appear"],
                'kiln_type': st.session_state[f"{loc_key}_type"],
                'transition_year': trans if isinstance(trans, int) else None,
                'demolished': isinstance(demo, int),
                'demolished_year': demo if isinstance(demo, int) else None,
                'model_correct': {"✓": "Yes", "~": "Partial", "✗": "No"}.get(st.session_state[f"{loc_key}_correct"], "Yes"),
                'needs_expert_review': needs_review,
                'notes': st.session_state[f"{loc_key}_notes"],
                'timestamp': datetime.now().isoformat()
            }

        def submit(needs_review):
            if st.session_state[f"{loc_key}_presence"] is None:
                st.toast("⚠️ Select kiln presence (Y/N) before submitting", icon="⚠️")
                return
            if save_bd_result(build_entry(needs_review), loc):
                del st.session_state[f"{loc_key}_init"]
                if queue_filter in PENDING_QUEUES:
                    recent = st.session_state.bd_recent_submits
                    if loc not in recent:
                        recent.append(loc)
                    keep = REVIEW_WINDOW - 1
                    st.session_state.bd_recent_submits = recent[-keep:] if keep > 0 else []
                idx = st.session_state.bd_idx
                st.session_state.bd_goto_loc = locs[idx + 1] if idx < len(locs) - 1 else loc
                st.rerun(scope="app")

        with c3:
            if st.button("Submit ✓", type="primary", width="stretch", help="Save & next · Shortcut: S"):
                submit(False)
        with c4:
            if st.button("Doubt ⚠", width="stretch", help="Save flagged for expert review & next · Shortcut: X"):
                submit(True)
        with c5:
            if st.button("Skip ▷", width="stretch", help="Next without saving · Shortcut: W"):
                del st.session_state[f"{loc_key}_init"]
                if st.session_state.bd_idx < len(locs) - 1:
                    st.session_state.bd_idx += 1
                else:
                    st.session_state.bd_idx = 0
                st.rerun(scope="app")

    validation_controls()

    # =========================================================================
    # KEYBOARD SHORTCUTS (same as Validate)
    # =========================================================================
    st.iframe("""<script>
const P = window.parent;
const D = P.document;
function clickBtn(txt, exact) {
    const btns = Array.from(D.querySelectorAll('button'));
    const b = btns.find(el => {
        const t = (el.innerText || '').trim();
        return exact ? t === txt : t.includes(txt);
    });
    if (b) b.click();
}
if (P.__kilnKeyHandler) D.removeEventListener('keydown', P.__kilnKeyHandler, true);
P.__kilnKeyHandler = function(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
    const map = {
        'y': ['✓ Yes', true],  'n': ['✗ No', true],
        '1': ['FCBK', true], '2': ['CFCBK', true], '3': ['Zigzag', true], '4': ['Other', true],
        's': ['Submit', false], 'x': ['Doubt', false], 'w': ['Skip', false],
        'a': ['◀ Prev', false], 'd': ['Next ▶', false],
        'u': ['Unvalidated', false], 'r': ['Random', false],
    };
    const m = map[e.key.toLowerCase()];
    if (m) { e.preventDefault(); clickBtn(m[0], m[1]); }
};
D.addEventListener('keydown', P.__kilnKeyHandler, true);
</script>""", height=1)

    # =========================================================================
    # SIDEBAR: model note, shortcuts, recent submits, progress
    # =========================================================================
    with st.sidebar:
        st.markdown(f"**Validator:** {st.session_state.validator}")
        st.caption(f"{SECTION} · saving to `{BD_RESULTS.name}`")
        st.markdown("---")

        st.markdown("#### 🤖 Model Note")
        if model_note:
            st.info(model_note)
        else:
            st.caption("No model note for this location.")

        st.markdown("#### ⌨️ Shortcuts")
        st.markdown(
            "<kbd>Y</kbd>/<kbd>N</kbd> present · <kbd>1</kbd>–<kbd>4</kbd> type<br>"
            "<kbd>S</kbd> submit · <kbd>X</kbd> doubt · <kbd>W</kbd> skip<br>"
            "<kbd>A</kbd>/<kbd>D</kbd> prev/next · <kbd>U</kbd> unvalidated · <kbd>R</kbd> random",
            unsafe_allow_html=True)

        if pending:
            st.markdown("---")
            st.markdown("#### ✏️ Recent submits")
            st.caption(f"Saved, but kept in this queue for corrections. "
                       f"The oldest moves on after {REVIEW_WINDOW - 1} newer submits.")
            for p in reversed(pending):
                if p not in locs:
                    continue
                flag = " ⚠" if validated.get(p, {}).get('needs_expert_review', False) else ""
                if st.button(f"↩ {p}{flag}", key=f"bd_recent_{p}", width="stretch",
                             type="primary" if p == loc else "secondary"):
                    st.session_state.bd_idx = locs.index(p)
                    st.rerun()

    _render_sidebar_progress(ctx, df, validated, bd_all, region_validated, region_locs, division)

    # =========================================================================
    # PREFETCH: warm the image cache for the next location so "Next" is instant
    # =========================================================================
    if locs and st.session_state.bd_idx < len(locs) - 1:
        try:
            for p in find_images(locs[st.session_state.bd_idx + 1]).values():
                load_image_bytes(p)
        except Exception:
            pass


def _render_sidebar_progress(ctx, df, validated, bd_all, region_validated, region_locs, division):
    """Sidebar progress, validator counts, share report, CSV export and restore (all Bangladesh-only)."""
    with st.sidebar:
        st.markdown("---")
        st.markdown(f"#### 📊 Progress · :gray[{division}]")
        doubtful_entries = {k: v for k, v in region_validated.items() if v.get('needs_expert_review', False)}
        col1, col2 = st.columns(2)
        col1.metric("Validated", len(region_validated))
        col2.metric("Remaining", len(region_locs) - len(region_validated))
        col1, col2 = st.columns(2)
        col1.metric("⚠ Doubtful", len(doubtful_entries))
        col2.metric("✓ Confident", len(region_validated) - len(doubtful_entries))
        st.progress(len(region_validated) / len(region_locs) if region_locs else 0)
        if division != ALL_BD:
            n_bd_val = sum(1 for l in bd_all if l in validated)
            st.caption(f"All Bangladesh: {n_bd_val:,} / {len(bd_all):,} validated")

        st.markdown("##### By Validator")
        by_validator = {}
        for entry in region_validated.values():
            v = entry.get('validator', 'Unknown')
            by_validator[v] = by_validator.get(v, 0) + 1
        for v, count in sorted(by_validator.items(), key=lambda x: -x[1]):
            v_doubtful = sum(1 for e in region_validated.values()
                             if e.get('validator') == v and e.get('needs_expert_review', False))
            marker = "→ " if v == st.session_state.validator else ""
            st.markdown(f"{marker}**{v}**: {count} (⚠ {v_doubtful})")

        st.markdown("---")
        st.markdown("#### 📤 Share Status")
        st.caption("One-page Bangladesh snapshot to send on Slack / email.")
        if st.button("Generate report", width="stretch", key="bd_gen_report"):
            with st.spinner("Rendering report…"):
                bd_validated = {l: validated[l] for l in bd_all if l in validated}
                st.session_state.bd_share_report = ctx['build_status_report'](df, bd_validated, bd_all)
        report = st.session_state.get("bd_share_report")
        if report:
            stamp = datetime.now().strftime("%Y%m%d")
            c1, c2 = st.columns(2)
            c1.download_button("🖼️ PNG", report["png"], f"bangladesh_review_status_{stamp}.png", "image/png",
                               width="stretch", key="bd_dl_png")
            c2.download_button("📄 PDF", report["pdf"], f"bangladesh_review_status_{stamp}.pdf", "application/pdf",
                               width="stretch", key="bd_dl_pdf")

        if st.button("🔄 Refresh stats", width="stretch", key="bd_refresh"):
            st.rerun()
        if validated:
            csv = pd.DataFrame.from_dict(validated, orient='index').to_csv()
            st.download_button("📥 Download CSV", csv, "bangladesh_review_results.csv", "text/csv",
                               width="stretch", key="bd_dl_csv")

        with st.expander("📤 Restore from CSV Backup", expanded=False):
            st.caption("Upload a downloaded `bangladesh_review_results.csv` to restore the Bangladesh Review file "
                       "(the main results file is not touched).")
            uploaded_backup = st.file_uploader("Upload CSV", type=["csv"], key="bd_restore_csv_uploader",
                                               label_visibility="collapsed")
            if uploaded_backup is not None:
                if st.button("Apply & Restore Backup", type="primary", width="stretch", key="bd_restore_apply"):
                    try:
                        from restore_from_csv import parse_csv_text, merge_and_save
                        raw_text = uploaded_backup.getvalue().decode("utf-8", errors="replace")
                        entries = parse_csv_text(raw_text)
                        if entries:
                            success, msg = merge_and_save(entries, target_paths=[BD_RESULTS])
                            if success:
                                _load_bd_cached.clear()
                                st.toast(f"✅ Restored {len(entries):,} records!", icon="✅")
                                st.success(f"Restored {len(entries):,} records! Reloading...")
                                st.rerun()
                            else:
                                st.error(msg)
                        else:
                            st.error("No valid entries could be parsed from the uploaded CSV.")
                    except Exception as e:
                        st.error(f"Error restoring CSV: {e}")
