"""
Simplified NRSC Crawler Pipeline
Crawls website, extracts full content, downloads PDFs
Stores everything in folders (NO DATABASE)
With deduplication checks
"""

import subprocess
import sys
import os

def install_dependencies():
    """Install required packages"""
    print("\n" + "=" * 100)
    print("INSTALLING DEPENDENCIES")
    print("=" * 100)
    
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        print("\n[OK] Dependencies installed successfully")
        return True
    except Exception as e:
        print(f"\n✗ Error installing dependencies: {e}")
        return False

def run_crawler(max_pages=None):
    """Run the advanced crawler"""
    print("\n" + "=" * 100)
    print("RUNNING ADVANCED CRAWLER (FOLDER-BASED, NO DATABASE)")
    print("=" * 100)
    
    try:
        from nrsc_advanced_crawler import AdvancedNRSCCrawler
        
        print("\nInitializing crawler...")
        crawler = AdvancedNRSCCrawler()
        
        if max_pages:
            print(f"\nStarting crawl (max {max_pages} pages)...")
        else:
            print("\nStarting crawl (entire website - no limit)...")
        
        crawler.start_crawl("https://www.nrsc.gov.in/nrscnew/", max_pages=max_pages)
        
        # Print statistics
        stats = crawler.get_statistics()
        print("\n" + "=" * 100)
        print("CRAWL COMPLETED")
        print("=" * 100)
        print(f"[OK] Pages crawled: {stats['total_pages']}")
        print(f"[OK] PDFs downloaded: {stats['total_pdfs']}")
        print(f"✗ Failed URLs: {stats['failed_urls']}")
        print(f"[OK] Unique PDFs (deduped): {stats['unique_pdf_hashes']}")
        print(f"[OK] Unique pages (deduped): {stats['unique_page_hashes']}")
        print(f"[OK] Raw data (JSON) saved to: nrsc_raw_data/pages_json/")
        print(f"[OK] PDFs saved to: nrsc_raw_data/pdfs/")
        print(f"[OK] Progress saved to: nrsc_raw_data/visited_urls.txt")
        print("=" * 100)
        
        crawler.close()
        return True
    
    except Exception as e:
        print(f"\n✗ Error running crawler: {e}")
        import traceback
        traceback.print_exc()
        return False

def display_file_structure():
    """Display the created file structure"""
    print("\n" + "=" * 100)
    print("GENERATED FILE STRUCTURE")
    print("=" * 100)
    
    print("\nFolder Structure:")
    print("  📁 nrsc_raw_data/")
    print("    ├── 📁 pages_json/  ← Individual page JSON files (raw data)")
    print("    │   ├── page_00001_xxxxx.json")
    print("    │   ├── page_00002_xxxxx.json")
    print("    │   └── ...")
    print("    ├── 📁 pdfs/  ← All unique PDFs (no duplicates)")
    print("    │   ├── abc123hash.pdf")
    print("    │   ├── def456hash.pdf")
    print("    │   └── ...")
    print("    └── 📄 visited_urls.txt  ← Progress tracking")
    
    print("\nKey Features:")
    print("  [OK] NO DATABASE - Everything in folders")
    print("  [OK] DEDUPLICATION - No redundant files")
    print("  [OK] FULL CONTENT - Complete text extraction")
    print("  [OK] PDF EXTRACTION - Text extracted from PDFs")
    print("  [OK] PROGRESS TRACKING - Can resume from where you left")
    
    print("\n" + "=" * 100)

def main():
    """Main pipeline"""
    print("\n")
    print("█" * 100)
    print("ADVANCED NRSC CRAWLER - FOLDER-BASED PIPELINE")
    print("█" * 100)
    
    # Step 1: Install dependencies
    if not install_dependencies():
        print("\n✗ Failed to install dependencies. Exiting.")
        return False
    
    # Step 2: Run crawler
    print("\n" + "=" * 100)
    print("STEP 1: CRAWLING & EXTRACTION (FOLDER-BASED)")
    print("=" * 100)
    if not run_crawler(max_pages=None):  # None = crawl entire website
        print("\n✗ Failed to run crawler. Exiting.")
        return False
    
    # Display final structure
    display_file_structure()
    
    print("\n")
    print("█" * 100)
    print("[OK] PIPELINE COMPLETED SUCCESSFULLY")
    print("█" * 100)
    print("\nYou now have:")
    print("  1. Full page content extracted (not just headings)")
    print("  2. PDFs downloaded and text extracted")
    print("  3. No redundant/duplicate files (deduplication applied)")
    print("  4. All data stored in folders (NO DATABASE)")
    print("  5. Progress saved for resuming later")
    print("\nReady to use with your private server websites!")
    print("\n")
    
    return True

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)