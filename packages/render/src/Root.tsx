import { Composition } from "remotion";
import { Placeholder } from "./Placeholder";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="Placeholder"
      component={Placeholder}
      durationInFrames={90}
      fps={30}
      width={1920}
      height={1080}
    />
  );
};
