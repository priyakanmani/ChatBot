import json
import time
import logging
import re  # Added missing import
import pandas as pd
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
from urllib.parse import urljoin

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class ReactSPAScraper:
    def __init__(self, headless=True):
        self.headless = headless
        self.driver = None
        self.scraped_data = []
        
    def setup_driver(self):
        """Setup Chrome driver for React SPA scraping"""
        try:
            service = Service(ChromeDriverManager().install())
            chrome_options = Options()
            
            if self.headless:
                chrome_options.add_argument("--headless=new")
            
            # Essential options
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--window-size=1920,1080")
            
            # SSL and security settings
            chrome_options.add_argument("--ignore-certificate-errors")
            chrome_options.add_argument("--ignore-ssl-errors")
            chrome_options.add_argument("--allow-insecure-localhost")
            chrome_options.add_argument("--allow-running-insecure-content")
            
            # Bypass automation detection
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            
            # Performance optimizations
            chrome_options.add_argument("--disable-extensions")
            chrome_options.add_argument("--disable-notifications")
            chrome_options.add_argument("--disable-default-apps")
            chrome_options.add_argument("--disable-background-networking")
            
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # Execute JavaScript to bypass automation detection
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            logger.info("ChromeDriver initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to setup driver: {e}")
            return False

    def wait_for_react_content(self, timeout=45):
        """Wait for React content to load completely with multiple strategies"""
        try:
            # Strategy 1: Wait for body and some content
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Strategy 2: Wait for any visible content
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.XPATH, "//*[text()][string-length() > 10]"))
            )
            
            # Strategy 3: Scroll to trigger lazy loading
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(3)
            self.driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(2)
            
            # Additional wait for dynamic content
            time.sleep(5)
            
            return True
            
        except Exception as e:
            logger.warning(f"Content loading may be incomplete: {e}")
            return True  # Continue anyway

    def extract_react_content(self, url):
        """Extract content from React SPA with robust error handling"""
        try:
            logger.info(f"Navigating to: {url}")
            self.driver.get(url)
            
            # Wait for content with extended timeout
            self.wait_for_react_content(timeout=60)
            
            # Get the fully rendered HTML
            page_source = self.driver.page_source
            
            if not page_source or len(page_source) < 1000:
                logger.warning("Page source seems incomplete")
                return None
            
            soup = BeautifulSoup(page_source, 'html.parser')
            
            return self.extract_comprehensive_data(soup, url)
            
        except Exception as e:
            logger.error(f"Error extracting React content: {e}")
            return None

    def extract_comprehensive_data(self, soup, url):
        """Extract comprehensive data from rendered React content"""
        try:
            data = {
                'url': url,
                'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
                'basic_info': self.extract_basic_info(soup),
                'navigation': self.extract_navigation(soup),
                'content': self.extract_content(soup),
                'contact_info': self.extract_contact_info(soup),
                'media_content': self.extract_media_content(soup),
                'page_stats': self.extract_page_stats(soup)
            }
            
            return data
            
        except Exception as e:
            logger.error(f"Error in data extraction: {e}")
            return None

    def extract_basic_info(self, soup):
        """Extract basic page information"""
        info = {
            'title': soup.title.string if soup.title else 'No title found',
            'meta_description': '',
            'headings': {}
        }
        
        # Extract meta description
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc:
            info['meta_description'] = meta_desc.get('content', '')
        
        # Extract headings
        for i in range(1, 7):
            headings = soup.find_all(f'h{i}')
            info['headings'][f'h{i}'] = [h.get_text().strip() for h in headings if h.get_text().strip()]
        
        return info

    def extract_navigation(self, soup):
        """Extract navigation elements"""
        navigation = {
            'links': [],
            'menu_items': []
        }
        
        # Extract all links
        links = soup.find_all('a', href=True)
        for link in links:
            navigation['links'].append({
                'text': link.get_text().strip(),
                'url': link['href'],
                'title': link.get('title', '')
            })
        
        # Try to find menu items (common patterns)
        menu_selectors = ['nav', '.menu', '.navbar', '.navigation', '#menu']
        for selector in menu_selectors:
            menus = soup.select(selector)
            for menu in menus:
                menu_links = menu.find_all('a', href=True)
                for link in menu_links:
                    navigation['menu_items'].append({
                        'text': link.get_text().strip(),
                        'url': link['href']
                    })
        
        return navigation

    def extract_content(self, soup):
        """Extract main content"""
        content = {
            'text_content': [],
            'paragraphs': [],
            'lists': []
        }
        
        # Extract paragraphs
        paragraphs = soup.find_all('p')
        content['paragraphs'] = [p.get_text().strip() for p in paragraphs if p.get_text().strip()]
        
        # Extract list items
        lists = soup.find_all(['ul', 'ol'])
        for lst in lists:
            items = [li.get_text().strip() for li in lst.find_all('li')]
            content['lists'].append({
                'type': lst.name,
                'items': items
            })
        
        # Extract all text content (fallback)
        main_content = soup.find_all(['div', 'section', 'article'])
        for element in main_content:
            text = element.get_text().strip()
            if text and len(text) > 50:
                content['text_content'].append(text)
        
        return content

    def extract_contact_info(self, soup):
        """Extract contact information with regex patterns"""
        contact = {
            'emails': [],
            'phones': [],
            'social_media': []
        }
        
        # Extract from entire page text
        page_text = soup.get_text()
        
        # Extract emails
        try:
            emails = re.findall(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', page_text)
            contact['emails'] = list(set(emails))
        except:
            pass
        
        # Extract phone numbers (Indian format)
        try:
            phones = re.findall(r'(?:\+91[\s-]?)?[6-9]\d{9}', page_text)
            contact['phones'] = list(set(phones))
        except:
            pass
        
        # Extract social media links
        try:
            social_platforms = ['facebook', 'twitter', 'linkedin', 'instagram', 'youtube']
            social_links = soup.find_all('a', href=lambda x: x and any(platform in x.lower() for platform in social_platforms))
            
            for link in social_links:
                contact['social_media'].append({
                    'platform': next((p for p in social_platforms if p in link['href'].lower()), 'unknown'),
                    'url': link['href']
                })
        except:
            pass
        
        return contact

    def extract_media_content(self, soup):
        """Extract media content"""
        media = {
            'images': [],
            'iframes': []
        }
        
        # Extract images
        images = soup.find_all('img', src=True)
        for img in images:
            media['images'].append({
                'src': img['src'],
                'alt': img.get('alt', ''),
                'title': img.get('title', '')
            })
        
        # Extract iframes (videos, embeds)
        iframes = soup.find_all('iframe', src=True)
        for iframe in iframes:
            media['iframes'].append({
                'src': iframe['src'],
                'title': iframe.get('title', '')
            })
        
        return media

    def extract_page_stats(self, soup):
        """Extract page statistics"""
        stats = {
            'total_links': len(soup.find_all('a')),
            'total_images': len(soup.find_all('img')),
            'total_scripts': len(soup.find_all('script')),
            'total_styles': len(soup.find_all('style')) + len(soup.find_all('link', rel='stylesheet')),
            'page_size': len(str(soup))
        }
        return stats

    def scrape_website(self, url):
        """Main method to scrape website"""
        logger.info(f"Starting scrape: {url}")
        
        if not self.setup_driver():
            logger.error("Failed to setup driver")
            return None
        
        try:
            data = self.extract_react_content(url)
            if data:
                self.scraped_data.append(data)
                logger.info("Scrape completed successfully")
                return data
            else:
                logger.error("Scrape failed - no data extracted")
                return None
                
        except Exception as e:
            logger.error(f"Scrape failed with error: {e}")
            return None
            
        finally:
            self.close()

    def export_data(self, filename='scraped_data'):
        """Export scraped data"""
        if not self.scraped_data:
            logger.warning("No data to export")
            return False
        
        try:
            # Export to JSON
            with open(f'{filename}.json', 'w', encoding='utf-8') as f:
                json.dump(self.scraped_data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Data exported to {filename}.json")
            return True
            
        except Exception as e:
            logger.error(f"Export failed: {e}")
            return False

    def close(self):
        """Clean up resources"""
        if self.driver:
            try:
                self.driver.quit()
                logger.info("ChromeDriver closed")
            except:
                pass

def main():
    """Main function"""
    print("🚀 Starting React SPA Web Scraper")
    print("=" * 50)
    
    # Initialize scraper (set headless=False to see browser)
    scraper = ReactSPAScraper(headless=True)
    
    try:
        # Scrape KONGU website
        website_url = "https://kongu.ac.in"
        data = scraper.scrape_website(website_url)
        
        if data:
            print("✅ Scraping Successful!")
            print("=" * 50)
            print(f"📄 Title: {data['basic_info']['title']}")
            print(f"📧 Emails: {', '.join(data['contact_info']['emails'])}")
            print(f"📞 Phones: {', '.join(data['contact_info']['phones'])}")
            print(f"🔗 Links found: {data['page_stats']['total_links']}")
            print(f"🖼️ Images found: {data['page_stats']['total_images']}")
            print("=" * 50)
            
            # Export data
            if scraper.export_data('kongu_data'):
                print("💾 Data exported to kongu_data.json")
            else:
                print("❌ Data export failed")
        else:
            print("❌ Scraping failed - no data retrieved")
            
    except KeyboardInterrupt:
        print("\n⏹️ Scraping interrupted by user")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
    finally:
        scraper.close()
        print("🛑 Scraper stopped")

if __name__ == "__main__":
    main()