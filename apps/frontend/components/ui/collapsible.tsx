'use client';

import './ui-sdk.css';

// Brings ui-sdk's shared runtime (about 16 KB gzip) to a route that doesn't load it up
// front, so use it only where one does (settings) or behind a lazy boundary. Each use
// styles its own trigger and panel; globals.css drops web.css's chevron and type.
export { Collapsible, CollapsiblePanel, CollapsibleTrigger } from '@ui-sdk/react/collapsible';
