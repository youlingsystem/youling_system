
// 页面滚动监听，用于导航高亮
document.addEventListener('DOMContentLoaded', function() {
    const sections = document.querySelectorAll('section[id]');
    const navLinks = document.querySelectorAll('.navbar .nav-link[href^="#"]');
            
    window.addEventListener('scroll', function() {
        let current = '';
                
        sections.forEach(section => {
            const sectionTop = section.offsetTop;
            const sectionHeight = section.clientHeight;
            if (pageYOffset >= (sectionTop - sectionHeight / 3)) {
                current = section.getAttribute('id');
            }
        });
                
        navLinks.forEach(link => {
            link.classList.remove('active');
            if (link.getAttribute('href').indexOf(current) !== -1) {
                link.classList.add('active');
            }
        });
    });
            
    // 平滑滚动
    document.querySelectorAll('.navbar a[href^="#"], .hero-actions a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function (e) {
            e.preventDefault();
                    
            document.querySelector(this.getAttribute('href')).scrollIntoView({
                behavior: 'smooth'
            });
        });
    });
            
    // 标签页切换时重新加载iframe
    const tabs = document.querySelectorAll('button[data-bs-toggle="tab"]');
    tabs.forEach(tab => {
        tab.addEventListener('shown.bs.tab', function(e) {
            const target = e.target.getAttribute('data-bs-target');
            const iframe = document.querySelector(`${target} iframe`);
            if (iframe) {
                iframe.src = iframe.src;
            }
        });
    });

    const defaultTab = document.querySelector('#unified-tab');
    if (defaultTab && window.bootstrap?.Tab) {
        new window.bootstrap.Tab(defaultTab).show();
    }
});
