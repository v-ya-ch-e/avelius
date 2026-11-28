"use client";
import {useCallback, useEffect, useEffectEvent, useState} from "react";
import {StudioError} from "./http";

type View<T> =
  | {state:"idle" | "loading"; data?:undefined; error?:undefined}
  | {state:"ready"; data:T; error?:undefined}
  | {state:"error"; data?:undefined; error:StudioError};

/** The key includes the verified educator and all route/revision selectors used by load. */
export function useStudioRead<T>(key: string | null, load: (signal:AbortSignal) => Promise<T>): View<T> & {reload:()=>void} {
  const [generation, setGeneration] = useState(0);
  const reload = useCallback(() => setGeneration(value => value + 1), []);
  const [result, setResult] = useState<{key:string|null;generation:number;view:View<T>}>(
    {key,generation,view:{state:key === null ? "idle" : "loading"}},
  );
  if (result.key !== key || result.generation !== generation) {
    setResult({key,generation,view:{state:key === null ? "idle" : "loading"}});
  }
  const run = useEffectEvent(load);
  useEffect(() => {
    if (key === null) return;
    const controller = new AbortController();
    Promise.resolve().then(() => {
      controller.signal.throwIfAborted();
      return run(controller.signal);
    }).then(data => {
      if (!controller.signal.aborted) setResult({key, generation, view:{state:"ready",data}});
    }).catch(error => {
      if (!controller.signal.aborted) {
        setResult({key,generation,view:{state:"error",error:error instanceof StudioError ? error : new StudioError(503)}});
      }
    });
    return () => controller.abort();
  }, [key, generation]);
  if (key === null) return {state:"idle",reload};
  if (result?.key !== key || result.generation !== generation) return {state:"loading",reload};
  return {...result.view,reload};
}
