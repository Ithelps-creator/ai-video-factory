import { Composition } from "remotion";
import { EditorialShort, type ShortTimeline } from "./EditorialShort";
import editorialPreview from "./editorial-preview.json";
import { BlackHoleShort } from "./BlackHoleShort";
import { MyComposition } from "./Composition";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <MyComposition />
      <Composition
        id="EditorialShort"
        component={EditorialShort}
        width={1080}
        height={1920}
        fps={30}
        durationInFrames={1800}
        defaultProps={editorialPreview as ShortTimeline}
        calculateMetadata={({ props }) => ({
          width: props.width,
          height: props.height,
          fps: props.fps,
          durationInFrames: Math.round(props.duration * props.fps),
        })}
      />
      <Composition
        id="BlackHoleShort"
        component={BlackHoleShort}
        width={720}
        height={1280}
        fps={30}
        durationInFrames={450}
      />
    </>
  );
};
