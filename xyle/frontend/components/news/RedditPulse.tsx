type RedditPulseProps = {
  items: Array<{ subreddit: string; title: string; url: string; score: number }>;
};

export function RedditPulse({ items }: RedditPulseProps) {
  return (
    <div className="mt-4 rounded-xl border border-zinc-800/80 bg-zinc-950/40 p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-zinc-500">Reddit / Social Pulse</p>
      <p className="mt-1 text-xs text-zinc-500">Among analyzed Reddit posts — not representative public opinion.</p>
      <ul className="mt-3 space-y-2">
        {items.map((item) => (
          <li key={item.url} className="text-sm">
            <a href={item.url} target="_blank" rel="noreferrer" className="text-zinc-200 hover:text-white">
              r/{item.subreddit}: {item.title}
            </a>
            <span className="ml-2 text-xs text-zinc-500">score {item.score}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
