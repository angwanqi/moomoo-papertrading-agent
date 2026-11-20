import { createCloudAgentsClient } from './cloud-agents.mjs';
import { createDeskService } from './desk.mjs';
import { createHandler } from './handler.mjs';
import config from './desk-config.json' with { type: 'json' };
import seed from './desk-seed.json' with { type: 'json' };
const client = createCloudAgentsClient({ origin: config.origin, maxResponseBytes: 4 * 1024 * 1024 });
const service = createDeskService({ request: client.request, config, seed, secrets: [Deno.env.get('QODER_PAT')] });
Deno.serve(createHandler(service, config));
