import type { useZoom } from "./useZoom";

// Out, the zoom (back to 100%), and in, for a map in `useZoom`.
export function ZoomButtons({ zoom, min, max, z }: { zoom: number; min: number; max: number; z: Pick<ReturnType<typeof useZoom>, "zoomIn" | "zoomOut" | "reset"> }) {
  return (
    <div className="map-zoom" role="group" aria-label="Zoom">
      <button type="button" aria-label="Zoom out" disabled={zoom <= min} onClick={z.zoomOut}>
        −
      </button>
      <button type="button" aria-label={`Zoom ${Math.round(zoom * 100)}%, back to 100%`} title="Back to 100%" onClick={z.reset}>
        {Math.round(zoom * 100)}%
      </button>
      <button type="button" aria-label="Zoom in" disabled={zoom >= max} onClick={z.zoomIn}>
        +
      </button>
    </div>
  );
}
