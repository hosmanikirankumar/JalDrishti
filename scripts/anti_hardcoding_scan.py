#!/usr/bin/env python3
import os
import sys

# Define banned patterns
BANNED_PATTERNS = [
    "random.uniform",
    "np.random",
    "Math.random()",
    "faker",
    "mock_sensor",
    "simulated"
]

# Define directories to scan (relative to repo root)
SCAN_DIRS = ["ingestion", "processing", "models", "backend"]

def should_skip(path):
    # Skip any path containing 'tests' or 'fixtures' as part of the directory structure
    normalized_path = path.replace("\\", "/").lower()
    return "tests" in normalized_path or "fixtures" in normalized_path or "__pycache__" in normalized_path

def run_scan():
    violations = []
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    print("Starting Anti-Hardcoding Policy Scan...")
    print(f"Banned patterns: {BANNED_PATTERNS}")
    print(f"Scanning directories: {SCAN_DIRS}\n")
    
    for scan_dir in SCAN_DIRS:
        dir_path = os.path.join(repo_root, scan_dir)
        if not os.path.exists(dir_path):
            continue
            
        for root, _, files in os.walk(dir_path):
            if should_skip(root):
                continue
                
            for file in files:
                file_path = os.path.join(root, file)
                if should_skip(file_path):
                    continue
                    
                # Read file and look for banned patterns
                try:
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                        for line_num, line in enumerate(f, 1):
                            for pattern in BANNED_PATTERNS:
                                if pattern in line:
                                    violations.append({
                                        "file": os.path.relpath(file_path, repo_root),
                                        "line": line_num,
                                        "pattern": pattern,
                                        "content": line.strip()
                                    })
                except Exception as e:
                    print(f"Warning: Could not read file {file_path}: {e}")

    if violations:
        print("FAIL: Banned patterns detected in production code paths:")
        for v in violations:
            print(f"  {v['file']}:{v['line']} -> Found '{v['pattern']}': {v['content']}")
        print(f"\nTotal violations found: {len(violations)}")
        return False
        
    print("SUCCESS: No banned patterns found in production directories.")
    return True

if __name__ == "__main__":
    success = run_scan()
    sys.exit(0 if success else 1)
