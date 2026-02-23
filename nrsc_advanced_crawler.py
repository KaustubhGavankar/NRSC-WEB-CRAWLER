"""
Advanced NRSC Crawler with Full Content Extraction
- Folder-based storage only (no database)
- Deduplication checks to prevent redundant files
- Extracts full page text, PDFs, saves as JSON
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
from bs4 import BeautifulSoup
import time
from datetime import datetime
import json
import logging
import os
import hashlib
import re
from urllib.parse import urljoin, urlparse
from collections import deque
import pdfplumber
import requests

# Configure logging with UTF-8 encoding
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('nrsc_advanced_crawler.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class AdvancedNRSCCrawler:
    """
    Advanced crawler - folder-based storage only, with deduplication
    """
    
    def __init__(self, output_dir='nrsc_raw_data'):
        self.base_url = "https://www.nrsc.gov.in"
        self.domain = "nrsc.gov.in"
        self.output_dir = output_dir
        self.visited_urls = set()
        self.visited_urls_file = os.path.join(output_dir, 'visited_urls.txt')
        self.to_visit = deque()
        self.failed_urls = []
        self.pdf_hashes = set()  # For PDF deduplication
        self.page_hashes = set()  # For page deduplication
        self.pdf_storage = os.path.join(output_dir, 'pdfs')
        self.json_storage = os.path.join(output_dir, 'pages_json')
        self.page_counter = 0
        
        # Create directories
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.pdf_storage, exist_ok=True)
        os.makedirs(self.json_storage, exist_ok=True)
        
        # Initialize Selenium driver
        self.driver = None
        self.init_driver()
        
        # Load previous progress
        self.load_progress()
        
        logger.info(f"Advanced Crawler initialized (FOLDER-BASED, NO DATABASE)")
        logger.info(f"Output Directory: {os.path.abspath(output_dir)}")
    
    def init_driver(self):
        """Initialize Selenium WebDriver"""
        try:
            chrome_options = webdriver.ChromeOptions()
            chrome_options.add_argument('--start-maximized')
            chrome_options.add_argument('--disable-notifications')
            chrome_options.add_argument('--disable-popup-blocking')
            chrome_options.add_argument('--disable-blink-features=AutomationControlled')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            
            try:
                service = Service(ChromeDriverManager().install())
                self.driver = webdriver.Chrome(service=service, options=chrome_options)
            except Exception as e:
                logger.warning(f"WebDriver Manager failed: {e}. Trying direct Chrome...")
                self.driver = webdriver.Chrome(options=chrome_options)
            
            self.driver.set_page_load_timeout(30)
            logger.info("Selenium WebDriver initialized")
        except Exception as e:
            logger.error(f"Error initializing WebDriver: {e}")
            raise
    
    def load_progress(self):
        """Load previously visited URLs and discovered links from existing JSON files"""
        try:
            discovered_links = set()
            
            # Load from visited_urls.txt
            if os.path.exists(self.visited_urls_file):
                with open(self.visited_urls_file, 'r') as f:
                    self.visited_urls = set(line.strip() for line in f if line.strip())
                logger.info(f"Loaded {len(self.visited_urls)} previously visited URLs from file")
            
            # Also load from existing JSON files
            json_dir = self.json_storage
            if os.path.exists(json_dir):
                json_files = [f for f in os.listdir(json_dir) if f.endswith('.json')]
                for json_file in json_files:
                    try:
                        with open(os.path.join(json_dir, json_file), 'r', encoding='utf-8') as f:
                            data = json.load(f)
                            if 'url' in data:
                                self.visited_urls.add(data['url'])
                            
                            # Extract all links discovered from this page
                            if 'extracted_data' in data and 'links' in data['extracted_data']:
                                for link_info in data['extracted_data']['links']:
                                    if 'url' in link_info:
                                        link = link_info['url']
                                        if link and self.is_valid_url(link):
                                            discovered_links.add(link)
                    except:
                        pass
                
                logger.info(f"Marked {len(json_files)} existing JSON files as visited")
                logger.info(f"Found {len(discovered_links)} discovered links to potentially crawl")
                logger.info(f"Total visited URLs: {len(self.visited_urls)}")
                
                # Add discovered links to queue (excluding already visited)
                for link in discovered_links:
                    if link not in self.visited_urls:
                        self.to_visit.append(link)
                
                logger.info(f"Added {len(self.to_visit)} unvisited discovered links to queue")
                
        except Exception as e:
            logger.warning(f"Could not load progress: {e}")
    
    def save_progress(self):
        """Save visited URLs to file for persistence"""
        try:
            with open(self.visited_urls_file, 'w') as f:
                for url in sorted(self.visited_urls):
                    f.write(url + '\n')
        except Exception as e:
            logger.warning(f"Could not save progress: {e}")
    
    def normalize_url(self, url):
        """Normalize URL"""
        if not url:
            return None
        url = url.split('#')[0]
        url = url.strip()
        return url
    
    def is_valid_url(self, url):
        """Check if URL is valid and ONLY within NRSC domain"""
        if not url:
            return False
        try:
            parsed = urlparse(url)
            netloc = parsed.netloc.lower()
            
            # STRICT CHECK: Only allow NRSC domain and subdomains
            # Allow: nrsc.gov.in, www.nrsc.gov.in, bhuvan-app3.nrsc.gov.in, etc.
            # Block: Everything else (bhoonidhi, other sites, etc.)
            if netloc != "nrsc.gov.in" and not netloc.endswith(".nrsc.gov.in"):
                return False
            
            if parsed.scheme not in ['http', 'https']:
                return False
            
            return True
        except:
            return False
    
    def fetch_page_with_selenium(self, url):
        """Fetch page using Selenium with JavaScript rendering and scrolling"""
        try:
            logger.info(f"Fetching: {url}")
            self.driver.set_page_load_timeout(60)  # 60 second timeout for page load
            self.driver.get(url)
            time.sleep(1)  # Initial wait after page load
            
            # Wait for body element
            WebDriverWait(self.driver, 30).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Scroll page to trigger lazy-loaded content
            logger.info("Scrolling page to load dynamic content...")
            scroll_pause_time = 0.3
            screen_height = self.driver.execute_script("return window.innerHeight")
            i = 0
            
            # Scroll down in steps
            while i < 3:
                self.driver.execute_script(f"window.scrollBy(0, {screen_height});")
                time.sleep(scroll_pause_time)
                i += 1
            
            # Scroll back to top
            self.driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(0.5)
            
            # Try clicking on collapsible/accordion items
            try:
                ## Click buttons that might expand content
                buttons = self.driver.find_elements(By.CSS_SELECTOR, "button[aria-expanded='false'], [role='button'][aria-expanded='false']")
                for button in buttons[:5]:  # Click first 5 expandable items
                    try:
                        self.driver.execute_script("arguments[0].click();", button)
                        time.sleep(0.2)
                    except:
                        pass
            except:
                pass
            
            # Wait for any AJAX requests to complete
            time.sleep(1)
            
            return self.driver.page_source
        except Exception as e:
            logger.error(f"Error fetching {url}: {e}")
            return None
    
    def extract_full_content(self, soup, url):
        """Extract FULL page content"""
        content = {
            "title": self.extract_title(soup),
            "meta_description": self.extract_meta_description(soup),
            "full_text": "",
            "headings": [],
            "paragraphs": [],
            "links": [],
            "tables": [],
            "pdf_links": [],
            "images": []
        }
        
        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()
        
        # Extract full text
        full_text_parts = []
        
        # Extract headings
        for i, heading in enumerate(soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])):
            text = heading.get_text(strip=True)
            if text:
                content["headings"].append({"level": heading.name, "text": text, "position": i})
                full_text_parts.append(f"\n## {text}\n")
        
        # Extract paragraphs
        for i, para in enumerate(soup.find_all('p')):
            text = para.get_text(strip=True)
            if text and len(text) > 10:
                content["paragraphs"].append({"text": text, "position": i})
                full_text_parts.append(text)
        
        # Extract links
        for link in soup.find_all('a', href=True):
            link_text = link.get_text(strip=True)
            link_url = link.get('href', '')
            if link_url:
                normalized_url = self.normalize_url(urljoin(url, link_url))
                content["links"].append({
                    "text": link_text,
                    "url": normalized_url,
                    "full_url": link.get('href', '')
                })
                
                # Check if PDF
                if link_url.lower().endswith('.pdf'):
                    content["pdf_links"].append({
                        "text": link_text,
                        "url": normalized_url,
                        "full_url": link.get('href', '')
                    })
        
        # Extract tables
        for table_idx, table in enumerate(soup.find_all('table')):
            table_data = []
            for row in table.find_all('tr'):
                row_data = [cell.get_text(strip=True) for cell in row.find_all(['td', 'th'])]
                table_data.append(row_data)
            if table_data:
                content["tables"].append({"table_number": table_idx, "data": table_data})
                full_text_parts.append(f"\nTable {table_idx}:\n" + str(table_data))
        
        # Extract images
        for img in soup.find_all('img'):
            img_src = img.get('src', '')
            img_alt = img.get('alt', '')
            if img_src:
                full_img_url = self.normalize_url(urljoin(url, img_src))
                content["images"].append({"src": full_img_url, "alt": img_alt})
        
        # Combine full text
        content["full_text"] = "\n".join(full_text_parts)
        
        return content
    
    def extract_title(self, soup):
        """Extract page title"""
        title_tag = soup.find('title')
        if title_tag:
            return title_tag.get_text(strip=True)
        h1 = soup.find('h1')
        if h1:
            return h1.get_text(strip=True)
        return "Unknown"
    
    def extract_meta_description(self, soup):
        """Extract meta description"""
        meta = soup.find('meta', attrs={'name': 'description'})
        if meta:
            return meta.get('content', '')
        return ""
    
    def is_duplicate_content(self, content):
        """Check if page content is duplicate based on hash"""
        content_hash = hashlib.md5(content['full_text'].encode()).hexdigest()
        if content_hash in self.page_hashes:
            return True
        self.page_hashes.add(content_hash)
        return False
    
    def download_and_extract_pdf(self, pdf_url):
        """Download PDF and extract text (with deduplication)"""
        try:
            logger.info(f"Processing PDF: {pdf_url}")
            
            response = requests.get(pdf_url, timeout=30)
            response.raise_for_status()
            
            # Check for duplicate PDF using content hash
            pdf_hash = hashlib.md5(response.content).hexdigest()
            if pdf_hash in self.pdf_hashes:
                logger.info(f"PDF is duplicate (matching hash), skipping: {pdf_url}")
                return {
                    "status": "duplicate",
                    "url": pdf_url
                }
            
            self.pdf_hashes.add(pdf_hash)
            
            # Extract original filename from URL
            pdf_url_part = pdf_url.split('/')[-1]
            # Clean up URL parameters
            pdf_filename = pdf_url_part.split('?')[0] if '?' in pdf_url_part else pdf_url_part
            
            # If no filename in URL, use hash
            if not pdf_filename or pdf_filename == '':
                pdf_filename = pdf_hash + '.pdf'
            elif not pdf_filename.lower().endswith('.pdf'):
                pdf_filename = pdf_filename + '.pdf'
            
            pdf_path = os.path.join(self.pdf_storage, pdf_filename)
            
            # Handle filename conflicts (if same name exists, add counter)
            if os.path.exists(pdf_path):
                base_name, ext = os.path.splitext(pdf_filename)
                counter = 1
                while os.path.exists(os.path.join(self.pdf_storage, f"{base_name}_{counter}{ext}")):
                    counter += 1
                pdf_filename = f"{base_name}_{counter}{ext}"
                pdf_path = os.path.join(self.pdf_storage, pdf_filename)
                logger.info(f"Filename conflict, renamed to: {pdf_filename}")
            
            # Save PDF
            with open(pdf_path, 'wb') as f:
                f.write(response.content)
            
            file_size = len(response.content)
            logger.info(f"PDF saved: {pdf_filename} ({file_size} bytes)")
            
            # Extract text from PDF
            pdf_text = ""
            pdf_title = ""
            
            try:
                with pdfplumber.open(pdf_path) as pdf:
                    if pdf.metadata and pdf.metadata.get('Title'):
                        pdf_title = pdf.metadata['Title']
                    
                    for page_num, page in enumerate(pdf.pages):
                        pdf_text += f"\n--- Page {page_num + 1} ---\n"
                        pdf_text += page.extract_text() or ""
                
                logger.info(f"PDF text extracted: {len(pdf_text)} characters")
                
                return {
                    "filename": pdf_filename,
                    "title": pdf_title,
                    "text": pdf_text,
                    "file_size": file_size,
                    "status": "success",
                    "url": pdf_url
                }
            except Exception as e:
                logger.error(f"Error extracting PDF text: {e}")
                return {
                    "filename": pdf_filename,
                    "status": "extraction_failed",
                    "error": str(e),
                    "url": pdf_url
                }
        
        except Exception as e:
            logger.error(f"Error downloading PDF {pdf_url}: {e}")
            return {
                "status": "download_failed",
                "error": str(e),
                "url": pdf_url
            }
    
    def save_page_as_json(self, url, page_data):
        """Save page data as individual JSON file"""
        try:
            self.page_counter += 1
            json_filename = f"page_{self.page_counter:05d}_{hashlib.md5(url.encode()).hexdigest()}.json"
            json_path = os.path.join(self.json_storage, json_filename)
            
            # Save JSON
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(page_data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Page JSON saved: {json_filename}")
            return json_path
        except Exception as e:
            logger.error(f"Error saving page JSON: {e}")
            return None
    
    def crawl_page(self, url):
        """Crawl a single page with deduplication"""
        if url in self.visited_urls:
            logger.info(f"Already visited: {url}")
            return None
        
        try:
            # Fetch page with Selenium
            html_content = self.fetch_page_with_selenium(url)
            if not html_content:
                self.failed_urls.append(url)
                return None
            
            # Parse with BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Extract full content
            content = self.extract_full_content(soup, url)
            
            # Check for duplicate content
            if self.is_duplicate_content(content):
                logger.info(f"Duplicate content detected, skipping: {url}")
                self.visited_urls.add(url)
                return None
            
            # Prepare JSON data
            page_json_data = {
                "url": url,
                "title": content['title'],
                "meta_description": content['meta_description'],
                "full_text_content": content['full_text'],
                "extracted_data": {
                    "headings": content['headings'],
                    "paragraphs": content['paragraphs'],
                    "links": content['links'],
                    "tables": content['tables'],
                    "images": content['images'],
                    "pdf_links": content['pdf_links']
                },
                "visited_at": datetime.now().isoformat()
            }
            
            # Save page as JSON
            json_path = self.save_page_as_json(url, page_json_data)
            
            # Download and extract PDFs
            pdf_results = []
            for pdf_link in content['pdf_links']:
                pdf_result = self.download_and_extract_pdf(pdf_link['url'])
                pdf_results.append(pdf_result)
                
                # Update JSON with PDF extraction results
                if 'extraction' not in pdf_link:
                    pdf_link['extraction'] = pdf_result
            
            # Update JSON file with PDF data
            if pdf_results:
                with open(json_path, 'w', encoding='utf-8') as f:
                    json.dump(page_json_data, f, indent=2, ensure_ascii=False)
            
            self.visited_urls.add(url)
            logger.info(f"✓ Crawled: {url}")
            
            return self.page_counter
        
        except Exception as e:
            logger.error(f"Error crawling {url}: {e}")
            self.failed_urls.append(url)
            return None
    
    def discover_links(self, soup, current_url):
        """Discover links on a page - comprehensive scan"""
        links = []
        
        # Find all anchor tags
        for link in soup.find_all('a', href=True):
            href = link.get('href', '')
            if href:
                normalized = self.normalize_url(urljoin(current_url, href))
                if self.is_valid_url(normalized) and normalized not in self.visited_urls:
                    links.append(normalized)
        
        # Also find URLs in onclick attributes
        for element in soup.find_all(onclick=True):
            onclick = element.get('onclick', '')
            # Look for URLs in onclick handlers
            import re
            urls_in_onclick = re.findall(r"['\"]([^'\"]*\.php[^'\"]*)['\"]", onclick)
            for url in urls_in_onclick:
                normalized = self.normalize_url(urljoin(current_url, url))
                if self.is_valid_url(normalized) and normalized not in self.visited_urls:
                    links.append(normalized)
        
        # Return unique links
        return list(set(links))
    
    def start_crawl(self, start_urls=None, max_pages=None):
        """Start crawling - process ALL discovered pages from multiple entry points"""
        # Default entry points if not specified
        if start_urls is None:
            start_urls = [
                "https://www.nrsc.gov.in/nrscnew/",
                "https://www.nrsc.gov.in/",
                "https://www.nrsc.gov.in/nrscnew/User_Panel/nrsc_intro.php"
            ]
        elif isinstance(start_urls, str):
            start_urls = [start_urls]
        
        # Add all entry points to queue
        for url in start_urls:
            if url not in self.to_visit and url not in self.visited_urls:
                self.to_visit.append(url)
        
        pages_crawled = 0
        total_discovered = 0
        
        logger.info(f"\nStarting crawl from {len(start_urls)} entry points")
        for url in start_urls:
            logger.info(f"  - {url}")
        logger.info(f"Queue size: {len(self.to_visit)} | Already visited: {len(self.visited_urls)}")
        
        while self.to_visit:
            if max_pages and pages_crawled >= max_pages:
                logger.info(f"Reached max pages limit: {max_pages}")
                break
            
            
            url = self.to_visit.popleft()
            
            if url in self.visited_urls:
                continue
            
            logger.info(f"\n{'='*80}")
            logger.info(f"Crawling [{pages_crawled + 1}]: {url}")
            logger.info(f"Queue: {len(self.to_visit)} | Discovered: {total_discovered}")
            logger.info(f"{'='*80}")
            
            page_id = self.crawl_page(url)
            
            if page_id:
                pages_crawled += 1
                
                # Discover new links
                try:
                    html = self.fetch_page_with_selenium(url)
                    soup = BeautifulSoup(html, 'html.parser')
                    new_links = self.discover_links(soup, url)
                    
                    # Discover ALL links (no limit - crawl entire website)
                    added_count = 0
                    for link in new_links:
                        if link not in self.to_visit and link not in self.visited_urls:
                            self.to_visit.append(link)
                            added_count += 1
                            total_discovered += 1
                    
                    if added_count > 0:
                        logger.info(f"[+] Added {added_count} new links (Queue now: {len(self.to_visit)})")
                except Exception as e:
                    logger.error(f"Error discovering links: {e}")
            else:
                logger.warning(f"Failed to crawl this page")
            
            # Save progress regularly
            if pages_crawled % 5 == 0:
                self.save_progress()
                logger.info(f"[PROGRESS] {pages_crawled} pages saved")
            
            time.sleep(0.3)  # Minimal delay between pages
        
        # Final save
        self.save_progress()
        
        logger.info(f"\n{'='*80}")
        logger.info(f"CRAWL COMPLETE")
        logger.info(f"Total pages crawled: {pages_crawled}")
        logger.info(f"Total discovered: {total_discovered}")
        logger.info(f"Failed URLs: {len(self.failed_urls)}")
        logger.info(f"Remaining in queue: {len(self.to_visit)}")
        logger.info(f"Raw data saved to: {os.path.abspath(self.json_storage)}")
        logger.info(f"PDFs saved to: {os.path.abspath(self.pdf_storage)}")
        logger.info(f"{'='*80}")
    
    def close(self):
        """Close Selenium driver"""
        if self.driver:
            self.driver.quit()
            logger.info("Selenium driver closed")
    
    def get_statistics(self):
        """Get crawl statistics"""
        json_count = len([f for f in os.listdir(self.json_storage) if f.endswith('.json')])
        pdf_count = len([f for f in os.listdir(self.pdf_storage) if f.endswith('.pdf')])
        
        return {
            "total_pages": json_count,
            "total_pdfs": pdf_count,
            "failed_urls": len(self.failed_urls),
            "unique_pdf_hashes": len(self.pdf_hashes),
            "unique_page_hashes": len(self.page_hashes)
        }


if __name__ == "__main__":
    crawler = AdvancedNRSCCrawler()
    
    try:
        # Start with multiple entry points and resume from where we left off
        crawler.start_crawl(
            start_urls=[
                "https://www.nrsc.gov.in/nrscnew/",
                "https://www.nrsc.gov.in/",
                "https://www.nrsc.gov.in/nrscnew/User_Panel/nrsc_intro.php"
            ],
            max_pages=None
        )
        
        stats = crawler.get_statistics()
        print("\n" + "="*80)
        print("CRAWL STATISTICS")
        print("="*80)
        print(f"Pages crawled: {stats['total_pages']}")
        print(f"PDFs downloaded: {stats['total_pdfs']}")
        print(f"Failed URLs: {stats['failed_urls']}")
        print(f"Unique PDFs (no duplicates): {stats['unique_pdf_hashes']}")
        print(f"Unique pages (no duplicates): {stats['unique_page_hashes']}")
        print("="*80)
    
    finally:
        crawler.close()
