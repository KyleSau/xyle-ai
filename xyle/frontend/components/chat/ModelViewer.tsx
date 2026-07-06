"use client";

import { Suspense, useEffect, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { Center, OrbitControls, useGLTF } from "@react-three/drei";
import * as THREE from "three";

type ModelViewerProps = {
  url: string;
  className?: string;
};

function LoadedModel({ url }: { url: string }) {
  const { scene } = useGLTF(url);
  useEffect(() => {
    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
      }
    });
  }, [scene]);
  return (
    <Center>
      <primitive object={scene.clone()} />
    </Center>
  );
}

function ViewerCanvas({ url }: { url: string }) {
  return (
    <Canvas camera={{ position: [2.5, 2, 2.5], fov: 45 }} shadows>
      <color attach="background" args={["#111111"]} />
      <ambientLight intensity={0.55} />
      <directionalLight position={[4, 6, 3]} intensity={1.1} castShadow />
      <Suspense fallback={null}>
        <LoadedModel url={url} />
      </Suspense>
      <OrbitControls makeDefault enablePan enableZoom enableRotate />
    </Canvas>
  );
}

export function ModelViewer({ url, className }: ModelViewerProps) {
  const [error, setError] = useState<string | null>(null);

  return (
    <div className={`relative ${className ?? ""}`}>
      {error ? (
        <div className="flex h-72 items-center justify-center rounded-xl border border-rose-900/50 bg-rose-950/20 text-sm text-rose-300">
          Failed to load model: {error}
        </div>
      ) : (
        <div className="h-72 w-full overflow-hidden rounded-xl border border-zinc-800">
          <ErrorBoundary onError={setError}>
            <ViewerCanvas url={url} />
          </ErrorBoundary>
        </div>
      )}
    </div>
  );
}

function ErrorBoundary({ children, onError }: { children: React.ReactNode; onError: (msg: string) => void }) {
  return (
    <Suspense
      fallback={
        <div className="flex h-72 items-center justify-center bg-zinc-900/60 text-sm text-zinc-400">Loading 3D model…</div>
      }
    >
      <ModelErrorCatcher onError={onError}>{children}</ModelErrorCatcher>
    </Suspense>
  );
}

function ModelErrorCatcher({ children, onError }: { children: React.ReactNode; onError: (msg: string) => void }) {
  try {
    return <>{children}</>;
  } catch (e) {
    onError(e instanceof Error ? e.message : "Load failed");
    return null;
  }
}
