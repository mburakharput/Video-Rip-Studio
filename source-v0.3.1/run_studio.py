import sys
if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--self-test':
        from video_rip_studio.diagnostics import self_test
        sys.exit(self_test(sys.argv[2]))
    from video_rip_studio.ui import main
    main()
