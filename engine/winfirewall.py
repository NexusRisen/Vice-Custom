"""Windows Firewall and pairing (1.52.0): players hit CE-112025-1 ("can't find your other console") when Windows has no
inbound rule that lets the PS5 reach Save Garage on TCP 1004-1005 and UDP 1006.

status() reads, never changes: the inbound rules that cover those ports for Save Garage's program on the Private
profile, the network profiles in use (a Public network gets none of the Private rules), whether the firewall is on for
the Private profile, and the firewall products Windows Security Center knows about (Avast, Norton and others have their
own firewalls, which these rules don't reach). It runs one PowerShell command and parses its JSON, so nothing depends on
the language Windows is in.

allow() adds the two rules, only when the player clicks the button for it: one elevated netsh run (PowerShell's
Start-Process -Verb RunAs, so Windows shows its UAC prompt) that reads both add commands from a small script file in
Save Garage's data folder. Cancelling the prompt changes nothing. Afterwards status() is read again, so the page shows
what Windows really has. Experimental: not tested on a Windows PC by us yet.

1.53.0: status() also names the rules that block Save Garage (DisplayName, group, program, ports, profile, and where the
rule comes from: this computer, or group policy / MDM, which an administrator controls), because a block rule is often a
broad one (any program, any port) that wf.msc doesn't list under Python. A block rule counts on the Private profile and on
every profile a network is using now (a Public network's block rules apply to it). disable_blocks() turns off exactly the
local block rules the player was shown, by their unique Name, in one elevated PowerShell run (UAC prompt), after the
player clicked for it; it never deletes a rule and leaves group-policy rules alone. allow(public=True) also adds the two
rules for Public networks, only when the player chose that (off by default). Third-party firewalls are named with the
vendor, so the page can say where in each one to allow Save Garage.

All take run= (a function like subprocess.run) so the tests can mock Windows."""
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# the two rules, by name: the TCP one has the name the Help's PowerShell command used since 1.37.2, so a player who ran
# that already has it
RULE_TCP = 'Vice Custom PS5 TCP 1004-1005'
RULE_UDP = 'Vice Custom PS5 UDP 1006'
RULE_TCP_PUBLIC = RULE_TCP + ' Public'            # the same two for Public networks, only when the player asks for them
RULE_UDP_PUBLIC = RULE_UDP + ' Public'
MAX_DISABLE = 24                                  # rule Names per elevated run (they go on its command line)
NEEDED = (('TCP', 1004), ('TCP', 1005), ('UDP', 1006))
NOWIN = 0x08000000 if os.name == 'nt' else 0      # CREATE_NO_WINDOW
CANCELLED = 1223                                  # ERROR_CANCELLED: the UAC prompt was answered No

PS_STATUS = r"""
$ErrorActionPreference = 'SilentlyContinue'
$o = [ordered]@{}
$o.profiles = @(Get-NetConnectionProfile | ForEach-Object { [ordered]@{alias = [string]$_.InterfaceAlias; category = [string]$_.NetworkCategory} })
$o.firewall = @(Get-NetFirewallProfile | ForEach-Object { [ordered]@{name = [string]$_.Name; enabled = [string]$_.Enabled} })
$ports = @{}; Get-NetFirewallPortFilter -All | ForEach-Object { $ports[$_.InstanceID] = $_ }
$apps = @{}; Get-NetFirewallApplicationFilter -All | ForEach-Object { $apps[$_.InstanceID] = $_ }
if ($ports.Count -gt 0 -and $apps.Count -gt 0) {
  $o.rules = @(Get-NetFirewallRule -Direction Inbound -Enabled True | ForEach-Object {
    $p = $ports[$_.InstanceID]; $a = $apps[$_.InstanceID]
    if (-not $a -or (($a.Program -in @('', 'Any', $null)) -and ($a.Package -or $_.Owner))) { return }
    [ordered]@{name = [string]$_.DisplayName; action = [string]$_.Action; profile = [string]$_.Profile;
               protocol = [string]$p.Protocol; port = (@($p.LocalPort) -join ','); program = [string]$a.Program;
               id = [string]$_.Name; group = [string]$_.DisplayGroup; source = [string]$_.PolicyStoreSource;
               sourceType = [string]$_.PolicyStoreSourceType} })
} else {
  # Non-elevated users get Access Denied on Get-NetFirewallPortFilter/ApplicationFilter; use HNetCfg.FwPolicy2 COM API
  $fw = New-Object -ComObject HNetCfg.FwPolicy2
  if ($o.firewall.Count -eq 0 -and $fw) {
    $o.firewall = @(
      [ordered]@{name = 'Domain'; enabled = [string]$fw.FirewallEnabled(1)},
      [ordered]@{name = 'Private'; enabled = [string]$fw.FirewallEnabled(2)},
      [ordered]@{name = 'Public'; enabled = [string]$fw.FirewallEnabled(4)}
    )
  }
  $o.rules = @($fw.Rules | Where-Object {
    $_.Enabled -and $_.Direction -eq 1 -and
    [string]::IsNullOrEmpty($_.serviceName) -and
    [string]::IsNullOrEmpty($_.LocalAppPackageId) -and
    (-not ([string]::IsNullOrEmpty($_.ApplicationName) -and -not [string]::IsNullOrEmpty($_.LocalUserOwner)))
  } | ForEach-Object {
    $pm = [int]$_.Profiles
    $pnames = @()
    if (($pm -band 7) -eq 7) { $prof = 'Any' } else {
      if ($pm -band 1) { $pnames += 'Domain' }
      if ($pm -band 2) { $pnames += 'Private' }
      if ($pm -band 4) { $pnames += 'Public' }
      $prof = if ($pnames.Count) { $pnames -join ', ' } else { 'Any' }
    }
    $proto = switch ([int]$_.Protocol) { 6 { 'TCP' } 17 { 'UDP' } 256 { 'Any' } default { [string]$_.Protocol } }
    $lp = if ([string]::IsNullOrEmpty($_.LocalPorts) -or $_.LocalPorts -eq '*') { 'Any' } else { [string]$_.LocalPorts }
    $prog = if ([string]::IsNullOrEmpty($_.ApplicationName)) { 'Any' } else { [string]$_.ApplicationName }
    $act = if ($_.Action -eq 1) { 'Allow' } else { 'Block' }
    [ordered]@{name = [string]$_.Name; action = $act; profile = $prof;
               protocol = $proto; port = $lp; program = $prog;
               id = [string]$_.Name; group = [string]$_.Grouping; source = 'PersistentStore';
               sourceType = 'Local'} })
}
$o.thirdParty = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName FirewallProduct | ForEach-Object { [string]$_.displayName })
ConvertTo-Json -InputObject $o -Depth 4 -Compress
"""


def supported():
    return sys.platform == 'win32'


def _as_list(v):
    """ConvertTo-Json gives one item where a list of one was meant; nothing gives null."""
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _proto_ok(rule_proto, proto):
    p = str(rule_proto or 'Any').strip().upper()
    return p in ('ANY', '') or p == proto or p == {'TCP': '6', 'UDP': '17'}[proto]


def _port_ok(rule_port, port):
    """LocalPort as Windows gives it: Any, 1005, 1004-1005, a comma list of those, or keywords (RPC, PlayToDiscovery...)
    that never cover our ports."""
    for part in str(rule_port or 'Any').split(','):
        part = part.strip()
        if part.lower() in ('any', ''):
            return True
        m = re.fullmatch(r'(\d+)(?:-(\d+))?', part)
        if m and int(m[1]) <= port <= int(m[2] or m[1]):
            return True
    return False


def _profile_ok(rule_profile, profile='Private'):
    p = str(rule_profile or 'Any')
    return 'any' in p.lower() or profile.lower() in [x.strip().lower() for x in p.split(',')]


def _program_ok(rule_program, program):
    p = str(rule_program or 'Any').strip().strip('"')
    if p.lower() in ('any', ''):
        return True
    norm = lambda x: str(x).replace('/', '\\').lower()          # Windows paths: either slash, any case
    return norm(os.path.expandvars(p)) == norm(program)


# the profile each kind of network uses (Get-NetConnectionProfile's NetworkCategory)
CATEGORY = {'public': 'Public', 'private': 'Private', 'domainauthenticated': 'Domain'}

# third-party firewalls the page has a line for (where in each to allow Save Garage), by a word in the product's name
VENDORS = (('avast', 'avast'), ('avg', 'avg'), ('norton', 'norton'), ('symantec', 'norton'), ('mcafee', 'mcafee'),
           ('bitdefender', 'bitdefender'), ('eset', 'eset'), ('kaspersky', 'kaspersky'), ('comodo', 'comodo'),
           ('zonealarm', 'zonealarm'))


def vendor_of(name):
    words = re.findall(r'[a-z0-9]+', str(name).lower())
    joined = ''.join(words)
    for key, vendor in VENDORS:
        if key in words or (len(key) > 4 and key in joined):
            return vendor
    return ''


def _source(rule):
    """Where a rule comes from: 'local' (this computer, so it can be turned off here), 'policy' (group policy or MDM: an
    administrator controls it) or 'system' (Windows or a program keeps it: dynamic, generated, hard-coded)."""
    t = str(rule.get('sourceType') or '').strip().lower()
    if t in ('', 'local', 'none', 'hostfirewalllocal'):
        return 'local'
    if 'grouppolicy' in t or 'mdm' in t:
        return 'policy'
    return 'system'


def _matches(rule, proto, port, profile, program):
    return (_proto_ok(rule.get('protocol'), proto) and _port_ok(rule.get('port'), port)
            and _profile_ok(rule.get('profile'), profile) and _program_ok(rule.get('program'), program))


def _is(rule, action):
    return str(rule.get('action', '')).lower() == action


def evaluate(raw, program):
    """The page's view of status()'s raw JSON: what is missing, which rules block, and what to tell the player.
    missing: ports with no allow rule on the Private profile. blocked: ports a block rule covers on the Private profile or
    on a profile a network uses now (a block rule wins over any allow rule). blockRules: those rules, by name.
    publicMissing: when a network is Public, the ports with no allow rule on the Public profile."""
    rules = [r for r in _as_list(raw.get('rules')) if isinstance(r, dict)]
    fw = {str(f.get('name', '')).lower(): str(f.get('enabled', '')) for f in _as_list(raw.get('firewall')) if isinstance(f, dict)}
    on = lambda prof: fw.get(prof.lower(), 'True').lower() != 'false'   # NotConfigured means the default, which is on
    firewall_on = on('Private')
    profiles = [p for p in _as_list(raw.get('profiles')) if isinstance(p, dict)]
    in_use = {CATEGORY.get(str(p.get('category', '')).lower()) for p in profiles} - {None}
    public = sorted({str(p.get('alias', '')) for p in profiles if str(p.get('category', '')).lower() == 'public'})
    watch = [prof for prof in ('Private', 'Public', 'Domain') if (prof == 'Private' or prof in in_use) and on(prof)]

    missing, public_missing, blocked, block_rules = [], [], [], {}
    for proto, port in NEEDED:
        what = '%s %d' % (proto, port)
        hit = False
        for prof in watch:
            for r in rules:
                if _is(r, 'block') and _matches(r, proto, port, prof, program):
                    hit = True
                    key = r.get('id') or (r.get('name'), r.get('protocol'), r.get('port'), r.get('profile'), r.get('program'))
                    entry = block_rules.setdefault(str(key), {'rule': r, 'ports': []})
                    if what not in entry['ports']:
                        entry['ports'].append(what)
        if hit:
            blocked.append(what)
        elif firewall_on and not any(_is(r, 'allow') and _matches(r, proto, port, 'Private', program) for r in rules):
            missing.append(what)
        if public and on('Public') and not hit and not any(_is(r, 'allow') and _matches(r, proto, port, 'Public', program) for r in rules):
            public_missing.append(what)

    listed = []
    for entry in block_rules.values():
        r, src = entry['rule'], _source(entry['rule'])
        prog = str(r.get('program') or 'Any').strip().strip('"') or 'Any'
        listed.append({'id': str(r.get('id') or ''), 'name': str(r.get('name') or ''), 'group': str(r.get('group') or ''),
                       'program': prog, 'protocol': str(r.get('protocol') or 'Any'), 'port': str(r.get('port') or 'Any'),
                       'profile': str(r.get('profile') or 'Any'), 'source': str(r.get('source') or ''),
                       'sourceType': str(r.get('sourceType') or ''), 'from': src,
                       'local': src == 'local' and bool(r.get('id')), 'anyProgram': prog.lower() in ('any', ''),
                       'ports': entry['ports']})
    third = sorted({str(n) for n in _as_list(raw.get('thirdParty')) if n and 'windows' not in str(n).lower()})
    return {'supported': True, 'checked': True, 'firewallOn': firewall_on, 'program': str(program),
            'missing': missing, 'blocked': blocked, 'blockRules': listed,
            'needsRules': bool(missing or blocked),
            'public': public, 'publicMissing': public_missing,
            'thirdParty': third, 'thirdPartyInfo': [{'name': n, 'vendor': vendor_of(n)} for n in third]}


def status(program=None, run=subprocess.run):
    """What Windows has now (read only). Off Windows: {'supported': False}."""
    if not supported() and run is subprocess.run:
        return {'supported': False}
    program = program or sys.executable
    try:
        out = run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', PS_STATUS],
                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, creationflags=NOWIN)
        raw = json.loads((out.stdout or '').strip() or '{}')
    except (OSError, subprocess.SubprocessError, ValueError):
        return {'supported': True, 'checked': False}
    if not isinstance(raw, dict):
        return {'supported': True, 'checked': False}
    return evaluate(raw, program)


def netsh_script(program, private=True, public=False):
    """The add commands, as netsh -f reads them (one per line): the two for private networks, and the two for Public
    networks when the player chose that. program= keeps the rules to Save Garage itself, and remoteip=localsubnet to the
    network this computer is on."""
    out = ''
    for want, profile, tcp, udp in ((private, 'private', RULE_TCP, RULE_UDP), (public, 'public', RULE_TCP_PUBLIC, RULE_UDP_PUBLIC)):
        if want:
            common = 'dir=in action=allow program="%s" profile=%s remoteip=localsubnet enable=yes' % (program, profile)
            out += ('advfirewall firewall add rule name="%s" %s protocol=TCP localport=1004-1005\r\n'
                    'advfirewall firewall add rule name="%s" %s protocol=UDP localport=1006\r\n') % (tcp, common, udp, common)
    return out


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def _elevated(exe, args):
    """PowerShell that runs exe with args elevated (UAC prompt), waits, and exits with its code, or 1223 when the prompt
    was answered No."""
    return ("try { $p = Start-Process -FilePath %s -ArgumentList @(%s) -Verb RunAs -WindowStyle Hidden "
            "-Wait -PassThru -ErrorAction Stop; exit $p.ExitCode } catch { $e = $_.Exception; "
            "while ($e -and -not $e.NativeErrorCode) { $e = $e.InnerException }; "
            "if ($e -and $e.NativeErrorCode -eq 1223) { exit 1223 }; exit 2 }") % (_ps_quote(exe), ', '.join(_ps_quote(x) for x in args))


def elevate_command(script_path):
    """PowerShell that runs netsh -f <script> elevated."""
    return _elevated('netsh.exe', ['-f', '"%s"' % script_path])


def disable_script(ids):
    """PowerShell, run elevated, that turns off (never deletes) each local rule by its unique Name; exit 0 when all were
    turned off, 3 when any wasn't. The Names are compared as they are (-Name would read [ ] and * in them as wildcards)."""
    return ("$ids = @(%s); try { $r = @(Get-NetFirewallRule -PolicyStore PersistentStore -ErrorAction Stop | "
            "Where-Object { $ids -contains $_.Name }) } catch { exit 3 }; $bad = $ids.Count - $r.Count; "
            "foreach ($x in $r) { try { $x | Disable-NetFirewallRule -ErrorAction Stop } catch { $bad++ } }; "
            "if ($bad) { exit 3 }; exit 0") % ', '.join(_ps_quote(i) for i in ids)


def disable_command(ids):
    """The elevated PowerShell for disable_script(ids), handed over as -EncodedCommand (no script file to tamper with)."""
    enc = base64.b64encode(disable_script(ids).encode('utf-16-le')).decode('ascii')
    return _elevated('powershell.exe', ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', enc])


def _powershell(command, run, timeout):
    out = run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', command],
              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, creationflags=NOWIN)
    return out.returncode


def allow(data_dir, program=None, run=subprocess.run, public=False, private=True):
    """Add the rules, elevated, after the player clicked for it: the two for private networks, and with public=True the
    two for Public networks too. {'result': 'added'|'cancelled'|'failed', 'status': ...}"""
    if not supported() and run is subprocess.run:
        return {'result': 'failed', 'status': {'supported': False}}
    program = program or sys.executable
    if '"' in program or '\n' in program or not (private or public):
        return {'result': 'failed', 'status': status(program, run)}
    script = Path(data_dir) / 'firewall_rules.txt'
    try:
        script.write_text(netsh_script(program, private, public), encoding='utf-8', newline='')
        code = _powershell(elevate_command(script), run, 300)
    except (OSError, subprocess.SubprocessError):
        code = -1
    finally:
        try:
            script.unlink()
        except OSError:
            pass
    now = status(program, run)
    if code == CANCELLED:
        return {'result': 'cancelled', 'status': now}
    ok = now.get('checked') and not now.get('missing') and not now.get('blocked') and not (public and now.get('publicMissing'))
    return {'result': 'added' if code == 0 and ok else 'failed', 'status': now}


def disable_blocks(ids, program=None, run=subprocess.run):
    """Turn off the block rules the player was shown, after they clicked for it: only those of ids that still block Save
    Garage and come from this computer (group-policy rules are left alone), elevated, never deleted. Then read status()
    again. {'result': 'disabled'|'cancelled'|'failed', 'status': ..., 'skipped': [names an administrator controls]}"""
    if not supported() and run is subprocess.run:
        return {'result': 'failed', 'status': {'supported': False}}
    program = program or sys.executable
    before = status(program, run)
    if not before.get('checked'):
        return {'result': 'failed', 'status': before, 'skipped': []}
    wanted = {str(i) for i in (ids or []) if isinstance(i, str) and i}
    shown = [r for r in before.get('blockRules', []) if r['id'] in wanted]
    targets = [r['id'] for r in shown if r['local']][:MAX_DISABLE]
    skipped = [r['name'] for r in shown if not r['local']]
    if not targets:
        return {'result': 'failed' if before.get('blockRules') else 'disabled', 'status': before, 'skipped': skipped}
    try:
        code = _powershell(disable_command(targets), run, 300)
    except (OSError, subprocess.SubprocessError):
        code = -1
    now = status(program, run)
    if code == CANCELLED:
        return {'result': 'cancelled', 'status': now, 'skipped': skipped}
    left = {r['id'] for r in now.get('blockRules', [])} & set(targets)
    ok = code == 0 and now.get('checked') and not left
    return {'result': 'disabled' if ok else 'failed', 'status': now, 'skipped': skipped}
