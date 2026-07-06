const DISPLAY_TZ = "America/Los_Angeles";

export function formatBriefDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  if (!year || !month || !day) return isoDate;
  return new Intl.DateTimeFormat("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, day)));
}

export function formatBriefDateTime(isoDateTime: string, prefix = "Published"): string {
  const dt = new Date(isoDateTime);
  if (Number.isNaN(dt.getTime())) return isoDateTime;
  const datePart = new Intl.DateTimeFormat("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
    timeZone: DISPLAY_TZ,
  }).format(dt);
  const timePart = new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    minute: "2-digit",
    timeZone: DISPLAY_TZ,
    timeZoneName: "short",
  }).format(dt);
  return `${prefix} ${datePart} at ${timePart}`;
}

export function formatDigestWhen(digest: {
  date?: string;
  date_display?: string;
  published_at?: string;
  published_at_display?: string;
}): string {
  const dateLabel = digest.date_display || (digest.date ? formatBriefDate(digest.date) : "");
  const timeLabel =
    digest.published_at_display ||
    (digest.published_at ? formatBriefDateTime(digest.published_at) : "");
  if (dateLabel && timeLabel) return `${dateLabel} · ${timeLabel}`;
  return dateLabel || timeLabel;
}
