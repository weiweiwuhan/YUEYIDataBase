"""Explicit maintenance commands; application imports are deferred until run."""
import runpy
import sys

COMMANDS={
    'build-frontend':'aoi.cli.build_frontend', 'export-contract':'aoi.cli.export_contract',
    'ensure-deps':'aoi.cli.ensure_deps', 'users':'aoi.cli.manage_users',
    'provision-accounts':'aoi.cli.provision_accounts', 'setup-mysql':'aoi.cli.setup_mysql',
    'configure-offline':'aoi.cli.configure_offline', 'convert-checkpoint':'aoi.cli.convert_checkpoint',
    'diagnose-crm':'aoi.cli.diagnose_crm', 'diagnose-crm-data':'aoi.cli.diagnose_crm_data',
    'diagnose-crm-links':'aoi.cli.diagnose_crm_links', 'crm-replay':'aoi.crm.replay',
    'collect-bossard':'aoi.collector.run_bossard_collector', 'bossard-catalog':'aoi.collector.bossard_catalog',
    'backfill-previews':'aoi.cli.backfill_previews', 'verify-knowledge':'aoi.cli.verify_knowledge',
    'backup-data':'aoi.cli.backup_data', 'recover-data':'aoi.cli.recover_data', 'make-sample':'aoi.cli.make_sample', 'test':'aoi.cli.run_tests',
}

def main(argv=None):
    args=list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ('-h','--help'):
        print('Usage: python manage.py COMMAND [arguments]\n\nCommands:\n  '+'\n  '.join(COMMANDS));return
    command=args.pop(0)
    if command not in COMMANDS:raise SystemExit('Unknown command: '+command+'; use --help')
    previous=sys.argv
    try:
        sys.argv=['manage.py '+command,*args]
        runpy.run_module(COMMANDS[command],run_name='__main__',alter_sys=True)
    finally:sys.argv=previous
