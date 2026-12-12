// SPDX-License-Identifier: AGPL-3.0-only
// Music Video (ADR-0112): the shared API (packages/client) on the window's transport.
import { createMusicVideoApi } from "@wasifyai/client";
import { transport } from "./api";

export const musicvideo = createMusicVideoApi(transport);
