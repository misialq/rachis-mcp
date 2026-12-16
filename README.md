# Rachis MCP

An MCP server for exploring the Rachis ecosystem — browse distributions, plugins, semantic types, and actions, trace type compatibility, and diff release versions.

## Usage

### Option 1: Cloudflare Deployment (Hosted)

Add to your MCP client config (e.g. Claude Desktop):

```json
{
  "mcpServers": {
    "rachis": {
      "url": "https://rachis-mcp.ziemski.dev/mcp"
    }
  }
}
```

### Option 2: Local Stdio Execution

You can run Rachis MCP locally over stdio. 

#### Via `npx` (No installation needed)

Add to your MCP client config:

```json
{
  "mcpServers": {
    "rachis": {
      "command": "npx",
      "args": ["-y", "@misialq/rachis-mcp"]
    }
  }
}
```

#### Running/Building from Source

1. Clone and build the project:
   ```bash
   npm install
   npm run build:local
   ```
2. Configure your client to use the built local server:
   ```json
   {
     "mcpServers": {
       "rachis": {
         "command": "node",
         "args": ["/absolute/path/to/rachis-mcp/dist/src/stdio.js"]
       }
     }
   }
   ```

### Option 3: Docker

Run the stdio server inside a container — the MCP client launches `docker run -i` and communicates over stdin/stdout.

Use the prebuilt image from GitHub Container Registry (no build required):

```json
{
  "mcpServers": {
    "rachis": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "ghcr.io/misialq/rachis-mcp"]
    }
  }
}
```

Or build the image yourself from a checkout:

```bash
docker build -t rachis-mcp .
```

```json
{
  "mcpServers": {
    "rachis": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "rachis-mcp"]
    }
  }
}
```

`-i` keeps stdin open (required for stdio transport) and `--rm` removes the container when the client disconnects.

## Development

```bash
npm install
npm run dev          # local dev server (wrangler)
npm run build:local  # build local stdio binary
npm run start:local  # run local stdio server directly
npm test             # run tests
npm run deploy       # deploy to Cloudflare Workers
```

## Available Tools

This MCP server provides the following tools to interact with Rachis release versions, distributions, plugins, actions, and semantic types:

- **`compare_versions`**: Compares two schema (release) versions and returns added, removed, or changed actions.
  - `to_version` (required, string)
  - `from_version` (optional, string)
- **`find_compatible_actions`**: Finds actions that accept a specific semantic type.
  - `semantic_type` (required, string)
  - `version` (optional, string)
  - `plugin` (optional, string)
  - `distribution` (optional, string)
- **`find_consumers`**: Finds actions consuming specified artifact types.
  - `types` (required, array)
  - `match_mode` (optional, enum)
  - `version` (optional, string)
  - `plugin` (optional, string)
  - `distribution` (optional, string)
- **`find_input_type_candidates`**: Maps a free-text description of an input kind to likely semantic types and actions.
  - `kind` (required, string)
  - `limit` (optional, integer)
  - `version` (optional, string)
  - `plugin` (optional, string)
  - `distribution` (optional, string)
- **`find_producers`**: Finds actions that produce specified artifact types.
  - `types` (required, array)
  - `version` (optional, string)
  - `plugin` (optional, string)
  - `distribution` (optional, string)
- **`get_action_details`**: Retrieves details, inputs, outputs, and parameters for an action.
  - `plugin_name` (required, string)
  - `action_name` (required, string)
  - `version` (optional, string)
- **`get_type_details`**: Retrieves description and details for a semantic type.
  - `type_name` (required, string)
  - `version` (optional, string)
- **`list_actions`**: Lists all available actions. Optionally filter by distribution or plugin name.
  - `distribution` (optional, string)
  - `plugin` (optional, string)
  - `version` (optional, string)
- **`list_distributions`**: Lists all available Rachis distributions.
  - `version` (optional, string)
- **`list_plugins`**: Lists all available Rachis plugins.
  - `distribution` (optional, string)
  - `version` (optional, string)
- **`list_schema_versions`**: Lists available versions and identifies the latest.
  - No parameters.
- **`list_semantic_types`**: Lists all known semantic types.
  - `distribution` (optional, string)
  - `version` (optional, string)

### Standalone plugin discovery

Use `list_plugins({"version":"2026.10","distribution":"standalone"})` to discover independently released plugins. Lists, details, and type-compatibility queries accept the same optional `compatibility_policy`. The original response remains in `content`. Read `structuredContent.catalog` for the requested version, policy, catalog digest, selected revisions, repositories, compatibility evidence and refresh warnings.

Discovery defaults to `permissive`. Selection prefers a revision checked against the requested framework release, then an upstream declaration, then unknown compatibility. With `all`, explicitly incompatible revisions are also eligible at the lowest priority. Within a tier the most recent commit date wins, followed by descending revision ID. Legacy entries use the first day of their release month for ordering and have unknown provenance and compatibility. They become eligible starting with their recorded release. Official plugins take precedence and official distribution filters retain their release membership. For verified discovery, use e.g. `list_actions({"distribution":"standalone","version":"2026.10","compatibility_policy":"verified_only"})`. Use this policy for planning integrations.

A refresh failure retains earlier snapshots. Its warning describes the attempt and supplies no compatibility evidence. Historical comparisons use only the two original release files. If a previously embedded standalone plugin lacks coverage in the target file, its action IDs appear in `coverage_gaps`. To reproduce discovery, pin the server Git commit, request the same version and policy, and compare the returned digest.

To add a plugin, add its registered name, GitHub repository, fallback branch and environment directory to `.github/standalone-plugins.json`. Run **Refresh standalone plugins** manually or wait for the weekly run. It prefers the latest stable GitHub release, then the highest stable numeric version tag (optional v prefix), then the configured branch. Each resolves to a commit. The latest supported environment file supplies dependencies. The collector installs the pinned commit and checks the registered plugin, package version and installed Git provenance. Compatibility evidence comes from the running framework. Successful snapshots live under `src/schemas/standalone/<plugin>/<sha>.json`. The release workflow collects only official distributions.

To record explicit upstream compatibility before collecting a revision, add a manifest entry under `compatibility[commit_sha][rachis_release]` with a `status` of `declared` or `incompatible` and an `evidence` link. The collector records a successful framework check as `verified` for the release it actually ran.
