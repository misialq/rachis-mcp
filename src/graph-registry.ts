import { KnowledgeGraph } from "./graph.js";
import {
	AVAILABLE_VERSIONS,
	attempts,
	catalogDigest,
	getSchema,
	snapshots,
} from "./schema-registry.js";
import { toDisplayName } from "./action-utils.js";
import type { Plugin, Schema } from "./types.js";

export type Policy = "permissive" | "verified_only" | "all";
type Status = "verified" | "declared" | "unknown" | "incompatible";
export interface Snapshot {
	name: string;
	revision: string;
	source: string | null;
	plugin_version: string | null;
	revision_date: string;
	compatibility: Record<string, { status: Status; evidence: string }>;
	plugin: Plugin;
	legacy_release?: string;
}

const catalog: Snapshot[] = [...snapshots] as Snapshot[];
for (const release of AVAILABLE_VERSIONS) {
	const { schema } = getSchema(release);
	for (const name of schema.distributions.standalone?.plugins ?? []) {
		const [year, month] = release.split(".");
		catalog.push({
			name,
			revision: "legacy-" + release,
			source: null,
			plugin_version: null,
			revision_date: year + "-" + month.padStart(2, "0") + "-01",
			compatibility: {},
			plugin: schema.plugins[name],
			legacy_release: release,
		});
	}
}

const rank = { verified: 3, declared: 2, unknown: 1, incompatible: 0 };
export function resolveCatalog(
	base: Schema,
	version: string,
	policy: Policy,
	records: Snapshot[],
	failures: Record<string, { detail: string }> = {},
) {
	const embedded = new Set(base.distributions.standalone?.plugins ?? []);
	const official = new Set(
		Object.entries(base.distributions)
			.filter(([d]) => d !== "standalone")
			.flatMap(([, d]) => d.plugins),
	);
	const plugins = Object.fromEntries(
		Object.entries(base.plugins).filter(([id]) => !embedded.has(id) || official.has(id)),
	);
	const officialIds = new Set(Object.keys(plugins).map(toDisplayName));
	const types = { ...base.types };
	const officialTypes = new Set(
		Object.values(plugins).flatMap((p) => Object.keys(p.types ?? {})),
	);
	for (const id of embedded)
		for (const type of Object.keys(base.plugins[id]?.types ?? {})) {
			if (!officialTypes.has(type)) delete types[type];
		}
	const status = (s: Snapshot) => s.compatibility[version]?.status ?? "unknown";
	const available = records.filter(
		(s) =>
			!officialIds.has(toDisplayName(s.name)) &&
			(!s.legacy_release ||
				s.legacy_release.localeCompare(version, "en", { numeric: true }) <= 0),
	);
	const eligible = available.filter(
		(s) =>
			policy === "all" ||
			(policy === "verified_only" ? status(s) === "verified" : status(s) !== "incompatible"),
	);
	eligible.sort(
		(a, b) =>
			rank[status(b)] - rank[status(a)] ||
			b.revision_date.localeCompare(a.revision_date) ||
			b.revision.localeCompare(a.revision),
	);
	const selected = new Set<string>();
	const standalone = [];
	for (const s of eligible) {
		const id = toDisplayName(s.name);
		if (selected.has(id)) continue;
		selected.add(id);
		plugins[s.name] = s.plugin;
		for (const [key, value] of Object.entries(s.plugin.types ?? {})) types[key] ??= value;
		const warnings = [];
		if (status(s) !== "verified")
			warnings.push("Compatibility with " + version + " is " + status(s) + ".");
		if (failures[s.name]) warnings.push(failures[s.name].detail);
		standalone.push({
			name: s.name,
			revision: s.revision,
			source: s.source,
			plugin_version: s.plugin_version,
			status: status(s),
			evidence: s.compatibility[version]?.evidence ?? null,
			warnings,
		});
	}
	const distributions = { ...base.distributions };
	if (available.length || embedded.size) {
		distributions.standalone = { plugins: standalone.map((s) => s.name).sort() };
	}
	return { schema: { ...base, types, plugins, distributions }, standalone };
}

const graphCache = new Map<
	string,
	{ graph: KnowledgeGraph; standalone: ReturnType<typeof resolveCatalog>["standalone"] }
>();
export function getGraph(version?: string, policy: Policy = "permissive") {
	const base = getSchema(version);
	const key = [base.version, policy, catalogDigest].join("/");
	let entry = graphCache.get(key);
	if (!entry) {
		const { schema, standalone } = resolveCatalog(
			base.schema,
			base.version,
			policy,
			catalog,
			attempts,
		);
		entry = { graph: new KnowledgeGraph(schema), standalone };
		graphCache.set(key, entry);
	}
	return {
		graph: entry.graph,
		version: base.version,
		catalog: {
			digest: catalogDigest,
			policy,
			version: base.version,
			standalone: entry.standalone,
			refresh_warnings: attempts,
		},
	};
}
