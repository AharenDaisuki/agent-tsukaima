import { Config } from "@remotion/cli/config";

declare const process: { cwd(): string };

const root = process.cwd();

Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
Config.setPublicDir("sample");

// Topic templates live outside this package, so resolve their imports from here.
Config.overrideBundlerConfig((config) => ({
  ...config,
  resolve: {
    ...config.resolve,
    modules: [...(config.resolve?.modules ?? ["node_modules"]), `${root}/node_modules`],
    alias: { ...config.resolve?.alias, "@tsukaima/sdk": `${root}/src/sdk.ts` },
  },
}));
