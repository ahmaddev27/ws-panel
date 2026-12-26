import os, sys
if os.environ.get("WS_THROWAWAY") != "yes": sys.exit("Only for a machine that you can throw away: these tests rebuild users, web server settings and a database. If this is one: export WS_THROWAWAY=yes")
