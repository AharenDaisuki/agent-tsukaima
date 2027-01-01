import type { Transitions } from "@tsukaima/sdk";

const ZOOM_FROM_SCALE = 0.8;
const ZOOM_SCALE_DELTA = 0.2;

const transitions: Transitions = {
  zoom: ({ enter, exit }) => ({
    opacity: exit,
    transform: `scale(${ZOOM_FROM_SCALE + enter * ZOOM_SCALE_DELTA})`,
  }),
};

export default transitions;
