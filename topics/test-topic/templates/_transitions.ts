import type { Transitions } from "@tsukaima/sdk";

const transitions: Transitions = {
  zoom: ({ enter, exit }) => ({ opacity: exit, transform: `scale(${0.8 + enter * 0.2})` }),
};

export default transitions;
