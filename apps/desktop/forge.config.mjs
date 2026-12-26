/**
 * Electron Forge configuration: how the shell is packaged.
 *
 * The archive (app.asar) holds only this package's own code. The Next.js build
 * and the backend launcher sit beside it as resources: a server cannot run
 * with its working folder inside an archive, and Python cannot read a script
 * from one. The Python runtime is not bundled yet (PLAN.md), so a packaged
 * app cannot start its backend.
 */

import { FuseV1Options, FuseVersion } from '@electron/fuses';
import { FusesPlugin } from '@electron-forge/plugin-fuses';

const BACKEND_LAUNCHER = '/src/backend_launcher.py';

/** True for a path, relative to this folder, that stays out of the archive. */
export function outsideTheArchive(path) {
  if (path === '' || path === '/package.json' || path === '/src') return false;
  return !path.startsWith('/src/') || path === BACKEND_LAUNCHER;
}

const config = {
  packagerConfig: {
    asar: true,
    // Without an extension: the packager adds the one its platform uses (.icns on macOS).
    icon: 'assets/icon',
    ignore: outsideTheArchive,
    extraResource: ['build/frontend', `.${BACKEND_LAUNCHER}`],
  },
  makers: [{ name: '@electron-forge/maker-zip', platforms: ['darwin'] }],
  plugins: [
    new FusesPlugin({
      version: FuseVersion.V1,
      // Every fuse is named, so an Electron upgrade that adds one fails the build.
      strictlyRequireAllFuses: true,
      // Flipping a fuse breaks the ad-hoc signature Apple Silicon needs to run.
      resetAdHocDarwinSignature: true,
      [FuseV1Options.RunAsNode]: false,
      [FuseV1Options.EnableCookieEncryption]: true,
      [FuseV1Options.EnableNodeOptionsEnvironmentVariable]: false,
      [FuseV1Options.EnableNodeCliInspectArguments]: false,
      [FuseV1Options.EnableEmbeddedAsarIntegrityValidation]: true,
      [FuseV1Options.OnlyLoadAppFromAsar]: true,
      [FuseV1Options.LoadBrowserProcessSpecificV8Snapshot]: false,
      [FuseV1Options.GrantFileProtocolExtraPrivileges]: false,
      [FuseV1Options.WasmTrapHandlers]: true,
    }),
  ],
};

export default config;
