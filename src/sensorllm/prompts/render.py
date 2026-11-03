"""Render HAR prompts with the vendored IoT-Agent template (upstream commit 1af61d1).

We do not re-type the baseline's prompt; we execute their own
``gen_prompt_template_with_rag_imu`` from ``third_party/iot_agent/common/generate_prompt.py``
(vendored byte-for-byte) and render the returned Jinja template.

Loader shim — why: the vendored ``generate_prompt.py`` begins with ``from imports import *``.
Upstream ``imports.py`` first imports Haystack, Gemini/OpenAI/Anthropic clients, torch,
matplotlib and a private ``openAI_API_key`` module, none of which the prompt builder needs
and some of which do not exist here. Its remainder (from ``EMBEDDER_MODEL = `` onward) is
pure constants (``Role_des``, ``content4retrieve_domain``, ...). We therefore build a module
named ``imports`` by exec-ing only that constants tail, with ``np`` bound to numpy (the
only external name ``generate_prompt.py`` uses via the star-import), register it in
``sys.modules`` *before* loading ``generate_prompt.py`` via ``spec_from_file_location``,
and restore ``sys.modules`` afterwards. The vendored files are never modified.

Two entry points:
- ``render_reference``: baseline behaviour — full per-class data_dict over all segments,
  test = seg[i], GT demo = seg[i+1], contrast demos = seg[0].
- ``render``: controlled-slot harness — three slots per class, so the caller chooses the
  test item and every demonstration explicitly. With ``demos_theirs``
  (``sensorllm.demos``, re-exported here) it must reproduce
  ``render_reference`` byte-for-byte (tests/test_fidelity.py).
"""

from __future__ import annotations

import importlib.util
import sys
import types
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import jinja2
import numpy as np

from sensorllm.data.hapt import LABEL2ID, Segment
from sensorllm.demos import CANDS3, demos_theirs

__all__ = [
    "CANDS2", "CANDS3", "QUERY3", "VENDOR_DIR", "demos_theirs", "render", "render2",
    "render_reference", "to_arrays",
    "vendored_generate_prompt",
]

VENDOR_DIR = Path(__file__).resolve().parents[3] / "third_party" / "iot_agent"
_CONSTANTS_MARKER = "EMBEDDER_MODEL = "

CANDS2: list[str] = ["WALKING", "STANDING"]

QUERY3 = (
    "Based on the given data, choose the activity that the subject is most likely to be "
    "performing from the following options:"
)

SegmentArrays = tuple[list[np.ndarray], list[np.ndarray]]


def _imports_shim() -> ModuleType:
    text = (VENDOR_DIR / "imports.py").read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    start = next(k for k, ln in enumerate(lines) if ln.startswith(_CONSTANTS_MARKER))
    mod = types.ModuleType("imports")
    mod.__dict__["np"] = np
    code = compile("".join(lines[start:]), str(VENDOR_DIR / "imports.py"), "exec")
    exec(code, mod.__dict__)  # noqa: S102 -- constants-only tail of vendored file; see docstring
    return mod


@cache
def vendored_generate_prompt() -> ModuleType:
    """Load the vendored ``common/generate_prompt.py`` with the constants-only ``imports``."""
    shim = _imports_shim()
    prev = sys.modules.get("imports")
    sys.modules["imports"] = shim
    try:
        path = VENDOR_DIR / "common" / "generate_prompt.py"
        spec = importlib.util.spec_from_file_location("_iot_agent_generate_prompt", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if prev is None:
            sys.modules.pop("imports", None)
        else:
            sys.modules["imports"] = prev
    return module


def to_arrays(seg: Segment) -> SegmentArrays:
    """Convert a segment to the baseline's per-axis layout ``([ax, ay, az], [gx, gy, gz])``."""
    acc, gyr = seg.acc, seg.gyr
    return [acc[:, 0], acc[:, 1], acc[:, 2]], [gyr[:, 0], gyr[:, 1], gyr[:, 2]]


def _render_jinja(template: str, kb_docs: Sequence[str], query: str) -> str:
    docs = [SimpleNamespace(content=d) for d in kb_docs]
    return jinja2.Template(template).render(query=query, documents_domain=docs)


def _call_template(data_dict: Mapping[int, Any], gt: str, i: int, cands: Sequence[str]) -> str:
    """Call the vendored template. 2 candidates -> its cls_num=2 path (contract_ans = the
    non-gt candidate; option string ``[gt, contract]``); 3+ -> its multi-class path."""
    gp = vendored_generate_prompt()
    args = SimpleNamespace(task_type="imu_HAR", cls_num=len(cands))
    contract = None
    if len(cands) == 2:
        (contract,) = [c for c in cands if c != gt]
    template, _ = gp.gen_prompt_template_with_rag_imu(
        args, LABEL2ID, data_dict, gt, contract, i, list(cands)
    )
    return template


def render_reference(
    data: Mapping[int, Sequence[Segment]],
    gt: str,
    i: int,
    cands: Sequence[str] = CANDS3,
    kb_docs: Sequence[str] = (),
) -> str:
    """Baseline prompt for test item ``data[gt][i]`` using their full data_dict.

    Works for 3+ candidates and for 2 (the template's cls_num=2 path)."""
    data_dict: dict[int, dict[str, list[list[np.ndarray]]]] = {}
    for cid, segs in data.items():
        arrs = [to_arrays(s) for s in segs]
        data_dict[cid] = {"total_acc": [a for a, _ in arrs], "body_gyro": [g for _, g in arrs]}
    return _render_jinja(_call_template(data_dict, gt, i, cands), kb_docs, QUERY3)


def render(
    test_seg: Segment,
    gt: str,
    demos: Mapping[str, Segment],
    kb_docs: Sequence[str] = (),
    cands: Sequence[str] = CANDS3,
) -> str:
    """Controlled-slot prompt: explicit test segment and one demonstration per candidate.

    Slot layout per class (3 slots): gt -> [_, test_seg, demos[gt]];
    contrast c -> [demos[c], _, _]. The template is called with i=1.
    """
    data_dict: dict[int, dict[str, list[Any]]] = {
        LABEL2ID[c]: {"total_acc": [None] * 3, "body_gyro": [None] * 3} for c in cands
    }

    def put(cls: str, slot: int, seg: Segment) -> None:
        acc, gyr = to_arrays(seg)
        data_dict[LABEL2ID[cls]]["total_acc"][slot] = acc
        data_dict[LABEL2ID[cls]]["body_gyro"][slot] = gyr

    put(gt, 1, test_seg)
    put(gt, 2, demos[gt])
    for c in cands:
        if c != gt:
            put(c, 0, demos[c])
    return _render_jinja(_call_template(data_dict, gt, 1, cands), kb_docs, QUERY3)


def render2(
    test_seg: Segment,
    gt: str,
    demos: Mapping[str, Segment],
    cands2: Sequence[str] = CANDS2,
    kb_docs: Sequence[str] = (),
) -> str:
    """Controlled-slot 2-cls prompt via the template's own cls_num=2 path, verbatim.

    That path always prints the option string ``[gt, contract]`` (GT first) and always puts
    the GT demo in EXAMPLE1 and the contrast demo in EXAMPLE2 — the audited GT-first
    property; we do not alter it here (see ``surgery.swap_option_order`` for the
    randomized-order arms). Slot layout: gt -> [_, test_seg, demos[gt]]; contract ->
    [demos[contract]]; template called with i=1. With ``demos_theirs`` this reproduces
    ``render_reference(..., cands=cands2)`` byte-for-byte (tests/test_fidelity.py).
    """
    if len(cands2) != 2 or gt not in cands2:
        raise ValueError(f"render2 needs 2 candidates including gt; got {cands2}, gt={gt}")
    (contract,) = [c for c in cands2 if c != gt]
    data_dict: dict[int, dict[str, list[Any]]] = {
        LABEL2ID[gt]: {"total_acc": [None] * 3, "body_gyro": [None] * 3},
        LABEL2ID[contract]: {"total_acc": [None], "body_gyro": [None]},
    }

    def put(cls: str, slot: int, seg: Segment) -> None:
        acc, gyr = to_arrays(seg)
        data_dict[LABEL2ID[cls]]["total_acc"][slot] = acc
        data_dict[LABEL2ID[cls]]["body_gyro"][slot] = gyr

    put(gt, 1, test_seg)
    put(gt, 2, demos[gt])
    put(contract, 0, demos[contract])
    return _render_jinja(_call_template(data_dict, gt, 1, cands2), kb_docs, QUERY3)
