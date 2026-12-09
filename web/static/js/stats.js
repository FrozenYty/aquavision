// What the statistics page draws, worked out from what /api/stats/* returned. Free of the DOM, so it is
// tested by running it (tests/web/test_stats_view.py). Each function takes one response and returns the
// figures, the caption and whether the card is empty, all from that one response: a caption and figures
// that come from two places can disagree, and a half-finished basis switch is exactly that.

export const BASIS = {
  reviewed: {
    label: "复核后结果",
    empty: "所选口径下没有目标框。可切换到原始识别结果查看。",
  },
  raw: {
    label: "原始识别结果",
    empty: "还没有识别结果。识别任务完成后，这里会按原始识别结果统计目标框。",
  },
};

const pct = (share) => `${(share * 100).toFixed(1)}%`;

// Species composition. The basis is the one the server says it counted (it echoes the parameter), so
// the caption can never describe a different basis from the numbers under it.
export function speciesView(data, { mock = false } = {}) {
  const basis = BASIS[data.basis] ? data.basis : "reviewed";
  const rows = (data.items ?? []).map((item) => ({
    class_code: item.class_code,
    box_count: item.count,
    share: item.share,
  }));
  const total = data.total;
  return {
    basis,
    caption: `近 ${data.days} 日目标框数 · ${BASIS[basis].label}${mock ? "（演示数据不区分口径）" : ""}`,
    total,
    rows,
    empty: total === 0,
    emptyText: BASIS[basis].empty,
  };
}

// The change from one day to the next, as a fraction; null when there is no baseline to compare with
// (the first day, or a previous day with no frames), which the page shows as a dash (AC-21).
export function dayOverDay(rows) {
  return rows.map((row, i) => {
    const before = i > 0 ? rows[i - 1].frames : 0;
    return before > 0 ? (row.frames - before) / before : null;
  });
}

export function formatChange(change) {
  if (change === null) return "—";
  const sign = change > 0 ? "+" : "";
  return `${sign}${(change * 100).toFixed(1)}%`;
}

// Daily capture. The server pads quiet days with zeros, so the list is never empty; a period with no
// frames at all is the empty state, not a flat line along the axis.
export function trendView(data) {
  const rows = data.items ?? [];
  const total = rows.reduce((sum, row) => sum + row.frames, 0);
  const changes = dayOverDay(rows);
  const last = changes.at(-1) ?? null;
  // The line joins each day to the next, so fewer than two days cannot be drawn: it
  // used to divide by rows.length - 1 and produce NaN for a one-day response.
  const tooShort = rows.length < 2;
  return {
    rows: rows.map((row, i) => ({ ...row, change: changes[i], changeText: formatChange(changes[i]) })),
    total,
    caption: `近 ${data.days} 日共 ${total} 帧 · 最近一日较前日 ${formatChange(last)}`,
    empty: total === 0 || tooShort,
    emptyText:
      total === 0
        ? `近 ${data.days} 日没有采集任何帧。去 <a href="capture.html">采集控制</a> 采一帧。`
        : '数据不足两天，画不出趋势。去 <a href="capture.html">采集控制</a> 至少再采一天。',
  };
}

// Quality rejection: the frames that passed and the frames sent back for a retake.
export function qualityView(data) {
  return {
    bars: [
      { key: "passed", label: "合格", value: data.total - data.rejected, tone: "success" },
      { key: "rejected", label: "需重拍", value: data.rejected, tone: "warning" },
    ],
    total: data.total,
    caption: `近 ${data.days} 日共 ${data.total} 帧 · 拦截率 ${pct(data.rate)}`,
    empty: data.total === 0,
    emptyText: `近 ${data.days} 日没有采集任何帧。去 <a href="capture.html">采集控制</a> 采一帧。`,
  };
}

// Review corrections: how reviewers changed the automatic result.
export function correctionsView(data) {
  return {
    bars: [
      { key: "modified", label: "改类别", value: data.modified, tone: "primary" },
      { key: "added", label: "补框", value: data.added, tone: "success" },
      { key: "rejected", label: "删框", value: data.rejected, tone: "danger" },
    ],
    total: data.total,
    caption: `近 ${data.days} 日共 ${data.total} 处人工修正`,
    empty: data.total === 0,
    emptyText: `近 ${data.days} 日还没有人工修正。去 <a href="review.html">复核工作台</a> 复核一帧。`,
  };
}

// Site distribution (FR-M5-02). One payload carries the day x site matrix and the site ranking, and
// this view builds the heat map's rows from the same matrix: one list in one order feeds both the
// heat map and the ranking table, so their values and their order cannot disagree (AC-20).
export function siteView(data) {
  const basis = BASIS[data.basis] ? data.basis : "reviewed";
  const dates = data.dates ?? [];
  const counts = new Map(
    (data.matrix ?? []).map((cell) => [`${cell.point_code}\u0000${cell.date}`, cell.count]),
  );
  const rows = (data.sites ?? []).map((site) => ({
    point_code: site.point_code,
    count: site.count,
    cells: dates.map((date) => ({
      date,
      count: counts.get(`${site.point_code}\u0000${date}`) ?? 0,
    })),
  }));
  rows.sort((a, b) => b.count - a.count || a.point_code.localeCompare(b.point_code));
  const total = rows.reduce((sum, row) => sum + row.count, 0);
  for (const row of rows) row.share = total ? row.count / total : 0;
  return {
    basis,
    dates,
    rows,
    total,
    caption: `近 ${data.days} 日点位目标密度 · ${BASIS[basis].label} · 共 ${total} 框`,
    empty: total === 0,
    emptyText:
      `近 ${data.days} 日还没有点位数据。识别任务完成后，这里会按点位与日期显示热力图和排名。`,
  };
}

// A site's own detail, read from the view the page already drew: the drill-down is a filter over the
// same numbers, not a second request that could answer differently.
export function siteDetail(view, pointCode) {
  const row = view.rows.find((item) => item.point_code === pointCode);
  if (!row) return null;
  const days = row.cells
    .filter((cell) => cell.count > 0)
    .map((cell) => `${cell.date.slice(5).replace("-", "/")} ${cell.count} 框`)
    .join("、");
  return {
    ...row,
    text: `${row.point_code} · 近 ${view.dates.length} 日 ${row.count} 框${days ? `：${days}` : ""}`,
  };
}
