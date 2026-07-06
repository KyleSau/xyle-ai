"use client";

type EmptyStateProps = {
  onPromptSelect?: (prompt: string) => void;
};

export function EmptyState(_props: EmptyStateProps) {
  return (
    <div className="flex h-full flex-col items-center justify-center px-4 pb-32 pt-16 text-center">
      <h1 className="text-3xl font-medium tracking-tight text-zinc-100">What can I help with?</h1>
    </div>
  );
}
