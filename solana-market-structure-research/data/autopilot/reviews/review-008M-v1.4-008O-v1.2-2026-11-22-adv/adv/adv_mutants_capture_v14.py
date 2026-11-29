#!/usr/bin/env python3
"""Extra mutants of capture_008m.py 1.3 and run_008m_v14.py, run against the frozen test_capture_008m.py with the shipped
mutate_capture_008m.run_one harness. Gap mutants (should be caught) and repair candidates (should pass, to show the cost):
  gap    runner_list_checks_required_only   only the five required list entries are hash-checked (the md says every listed file)
  gap    runner_record_on_runtimeerror_only the crash handler catches RuntimeError only (the fixture crash is a RuntimeError)
  gap    ua_line_allows_tab                 a TAB inside the User-Agent line is accepted
  gap    echoes_ignores_headers             the privacy needles are not looked for in headers
  repair failed_response_headers_dropped    headers of a failed response are not saved (they still are in 1.3)
  repair runner_record_on_any_exit          the record is written after a KeyboardInterrupt too (BaseException)
usage: python3 -B -I adv_mutants_capture_v14.py PROTOCOL_DIR WORK_DIR OUT.json [--jobs N]
"""
import concurrent.futures
import importlib.util
import json
import os
import sys

pdir, work, outp = sys.argv[1:4]
extra = dict(zip(sys.argv[4::2], sys.argv[5::2]))
os.makedirs(work)
spec = importlib.util.spec_from_file_location('mcap', os.path.join(pdir, 'mutate_capture_008m.py'))
mc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mc)
CAP, RUN = mc.CAP, mc.RUN
MUTANTS = [
    ('runner_list_checks_required_only', RUN, ['runner_list_check_refuses_before_any_step'],
     [("        if not os.path.isfile(fp) or sha_file(fp) != h:", "        if nm in REQUIRED and (not os.path.isfile(fp) or sha_file(fp) != h):")]),
    ('runner_record_on_runtimeerror_only', RUN, ['runner_crash_in_a_step_still_writes_the_record'],
     [("    except Exception as err:                          # a crash still leaves a record of what was captured",
       "    except RuntimeError as err:")]),
    ('ua_line_allows_tab', CAP, ['refuses_reused_run_dir_and_invalid_user_agents'],
     [("UA_LINE_RE = re.compile(r'[\\x21-\\x7e](?:[\\x20-\\x7e]*[\\x21-\\x7e])?')", "UA_LINE_RE = re.compile(r'[\\x21-\\x7e](?:[\\x09\\x20-\\x7e]*[\\x21-\\x7e])?')")]),
    ('echoes_ignores_headers', CAP, ['real_echoed_user_agent_never_written', 'real_upper_case_echoes_stopped'],
     [("    hay = ([body.decode('latin-1').lower()] + ['%s: %s' % (str(k).lower(), str(v).lower()) for k, v in headers.items()]",
       "    hay = ([body.decode('latin-1').lower()] + []")]),
    ('REPAIR_failed_response_headers_dropped', CAP, [],
     [("        if failed:\n            body = b''                                   # the body of a failed response is never saved (F2)\n",
       "        if failed:\n            body = b''                                   # the body of a failed response is never saved (F2)\n            headers = {}\n")]),
    ('REPAIR_runner_record_on_any_exit', RUN, [],
     [("    except Exception as err:                          # a crash still leaves a record of what was captured",
       "    except BaseException as err:                      # also Ctrl-C (KeyboardInterrupt) and SystemExit")]),
]
with concurrent.futures.ThreadPoolExecutor(max_workers=int(extra.get('--jobs', '1'))) as ex:
    res = dict(ex.map(lambda m: mc.run_one(pdir, work, *m), MUTANTS))
open(outp, 'w').write(json.dumps({'python': sys.version.split()[0], 'results': res}, indent=1, sort_keys=True) + '\n')
print(json.dumps({n: (r['failed_checks'], r['caught_by_intended_check']) for n, r in res.items()}, indent=1))
