import { AbsoluteFill } from "remotion";

export const Placeholder: React.FC = () => {
  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#111827",
        color: "#f9fafb",
        justifyContent: "center",
        alignItems: "center",
        fontFamily: "sans-serif",
      }}
    >
      <div style={{ fontSize: 72, fontWeight: 700 }}>Tsukaima</div>
      <div style={{ fontSize: 32, marginTop: 24 }}>Phase 0 placeholder composition</div>
    </AbsoluteFill>
  );
};
