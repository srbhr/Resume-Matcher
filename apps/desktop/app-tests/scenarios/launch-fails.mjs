/**
 * Something in the launch throws that nobody expected.
 */

import { Menu } from 'electron';

import './support.mjs';

// The first thing the launch does. Replaced before the app is ready, so before the launch.
Menu.setApplicationMenu = () => {
  throw new Error('synthetic failure in the launch');
};
