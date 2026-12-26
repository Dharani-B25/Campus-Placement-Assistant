(() => {
  if(matchMedia('(prefers-reduced-motion: reduce)').matches || !('IntersectionObserver' in window))return;
  const observer=new IntersectionObserver(entries=>{
    entries.forEach(entry=>{
      if(!entry.isIntersecting)return;
      const el=entry.target;el.classList.add('motion-enter');observer.unobserve(el);
    });
  },{threshold:0.08});
  document.querySelectorAll('.dashboard-hero,.stats div,.panel,.drive-card,.workspace-heading,.auth-card').forEach((el,i)=>{
    el.style.setProperty('--enter-delay',Math.min(i%4,3)*65+'ms');observer.observe(el);
  });
})();
