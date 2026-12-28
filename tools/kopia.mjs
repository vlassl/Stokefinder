// Nattlig kopia av molnet, som också håller gratisprojektet vaket. Körs på minidatorn, inte på GitHub.
// Inställningarna ligger utanför repot: C:\Backup\stokefinder\.env med SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY och SUPABASE_SECRET_KEY.
import { existsSync, readdirSync, unlinkSync, writeFileSync } from 'node:fs';
import path from 'node:path';

const mapp = process.argv[2] || 'C:/Backup/stokefinder';
const envFil = path.join(mapp, '.env');
if (existsSync(envFil)) process.loadEnvFile(envFil);
const { SUPABASE_URL: url, SUPABASE_PUBLISHABLE_KEY: publik, SUPABASE_SECRET_KEY: hemlig } = process.env;
if (!url || !(hemlig || publik)) { console.error('Saknar inställningar i ' + envFil); process.exit(1); }
const nu = new Date().toISOString();

if (!hemlig) {                            // utan hemlig nyckel: bara väckning, databasen svarar att läsning nekas
  const r = await fetch(url + '/rest/v1/profiler?select=id&limit=1', { headers: { apikey: publik } });
  if (r.status !== 401 && r.status !== 403 && !r.ok) { console.error(nu + ' väckningen misslyckades: HTTP ' + r.status); process.exit(1); }
  console.log(nu + ' väckt, ingen kopia: SUPABASE_SECRET_KEY saknas.');
} else {
  const las = async (tabell, ordning) => {
    const ut = [];
    for (let o = 0; ; o += 200) {
      const r = await fetch(`${url}/rest/v1/${tabell}?select=*&order=${ordning}&limit=200&offset=${o}`, { headers: { apikey: hemlig } });
      if (!r.ok) throw new Error(`${tabell}: HTTP ${r.status}`);
      const a = await r.json();
      ut.push(...a);
      if (a.length < 200) return ut;
    }
  };
  const dump = { tagen: nu, profiler: await las('profiler', 'id'), seshar: await las('seshar', 'user_id,id'), arsantal: await las('arsantal', 'user_id,ar') };
  const namn = `stokefinder-${nu.slice(0, 10)}.json`;
  writeFileSync(path.join(mapp, namn), JSON.stringify(dump));
  readdirSync(mapp).filter(f => /^stokefinder-\d{4}-\d\d-\d\d\.json$/.test(f)).sort().reverse().slice(60).forEach(f => unlinkSync(path.join(mapp, f)));
  console.log(`${namn}: ${dump.profiler.length} användare, ${dump.seshar.filter(s => !s.raderad).length} bilder och seshar.`);
}
