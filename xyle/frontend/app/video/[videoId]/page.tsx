import Link from "next/link";
import { ClaimVerificationTable } from "@/components/video/ClaimVerificationTable";
import { CommentSentimentChart, CommentStancePie, CommentTopicBars } from "@/components/video/CommentCharts";
import { CrapMeter } from "@/components/video/CrapMeter";
import { TranscriptStatusBadge } from "@/components/video/TranscriptStatusBadge";
import { VideoVerdictCard } from "@/components/video/VideoVerdictCard";
import { YouTubeEmbed } from "@/components/video/YouTubeEmbed";
import { fetchVideoDetail, fetchVideoReport } from "@/lib/video-api";

export default async function VideoDetailPage({ params }: { params: Promise<{ videoId: string }> }) {
  const { videoId } = await params;
  const data = await fetchVideoDetail(videoId);
  const report = await fetchVideoReport(videoId);
  const video = data.video;
  const claims = data.claims || [];
  const stats = data.comment_stats || {};

  return (
    <main className="mx-auto max-w-5xl px-4 py-8">
      <YouTubeEmbed videoId={video.youtube_video_id} title={video.title} />
      <div className="mt-6 flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold text-zinc-100">{video.title}</h1>
        <TranscriptStatusBadge status={video.transcript_status} />
      </div>
      <p className="mt-2 text-sm text-zinc-500">{video.channel_name}</p>

      <div className="mt-8 grid gap-4 lg:grid-cols-2">
        <CrapMeter
          percentage={video.crap_meter.percentage}
          label={video.crap_meter.label}
          breakdown={video.crap_meter.breakdown}
        />
        <VideoVerdictCard recommendation={video.recommendation} summary={video.summary} />
      </div>

      <section className="mt-10">
        <h2 className="mb-3 text-lg font-semibold text-zinc-200">Claim verification</h2>
        <ClaimVerificationTable claims={claims} />
      </section>

      <section className="mt-10 grid gap-4 md:grid-cols-2">
        {stats.sentiment && <CommentSentimentChart data={stats.sentiment} />}
        {stats.stance && <CommentStancePie data={stats.stance} />}
      </section>
      <p className="mt-2 text-xs text-zinc-500">
        Among {stats.comments_analyzed || 0} analyzed comments. Not representative public opinion.
      </p>

      {data.comment_clusters?.length > 0 && (
        <section className="mt-8">
          <CommentTopicBars
            data={data.comment_clusters.map((c: { topic_label: string; comment_count: number }) => ({
              topic: c.topic_label,
              count: c.comment_count,
            }))}
          />
        </section>
      )}

      {report?.markdown && (
        <section className="mt-10 rounded-2xl border border-zinc-800 bg-zinc-900/20 p-5 text-sm text-zinc-300 whitespace-pre-wrap">
          {report.markdown}
        </section>
      )}

      <Link href="/video" className="mt-8 inline-block text-sm text-sky-400 hover:underline">
        Back to video feed
      </Link>
    </main>
  );
}
