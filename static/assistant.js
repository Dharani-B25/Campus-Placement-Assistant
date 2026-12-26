(() => {
  const $=id=>document.getElementById(id);
  const launch=$('pa-launch'), panel=$('pa-panel'), close=$('pa-close');
  const mic=$('pa-mic'), input=$('pa-input'), status=$('pa-status'), messages=$('pa-messages');
  const form=$('pa-form'), send=$('pa-send'), language=$('pa-language');
  if(!launch)return;
  let loaded=false, listening=false, recognition=null, busy=false, recorder=null, stream=null, fallbackAvailable=false;
  const say=t=>{status.textContent=t};
  const autoVoice=$('pa-auto-voice'), stopVoice=$('pa-stop-voice');
  const onlineTamil=$('pa-online-tamil'), player=$('pa-online-player'), testTamil=$('pa-test-tamil');
  let voiceSequence=0, audioUrl=null;
  const isTamil=text=>Array.from(text).some(c=>c.charCodeAt(0)>=0x0b80 && c.charCodeAt(0)<=0x0bff);
  onlineTamil.addEventListener('change',()=>{
    if(onlineTamil.checked && !window.confirm('Tamil voice sends the reply text to Microsoft speech services. Replies may contain student information. Allow this for this tab?')){
      onlineTamil.checked=false;
    }
    testTamil.hidden=!onlineTamil.checked;
    if(!onlineTamil.checked)stopSpeech();
    say(onlineTamil.checked?'Online Tamil voice enabled for this tab.':'Online Tamil voice disabled.');
  });
  const synth=window.speechSynthesis;
  const voiceSupported=!!(synth && window.SpeechSynthesisUtterance);
  let activeUtterance=null;
  try{autoVoice.checked=localStorage.getItem('placementSpeakReplies')==='1'}catch{}
  if(!voiceSupported){
    autoVoice.checked=false;
    autoVoice.parentElement.title='Speech output is unavailable in this browser';
  }
  function stopSpeech(){
    activeUtterance=null;voiceSequence++;
    player.pause();player.hidden=true;player.removeAttribute('src');
    if(audioUrl){URL.revokeObjectURL(audioUrl);audioUrl=null}
    if(voiceSupported)synth.cancel();
    stopVoice.hidden=true;
    messages.querySelectorAll('.pa-read').forEach(b=>{b.textContent='Listen';b.setAttribute('aria-pressed','false')});
  }
  async function speakOnline(text,button){
    stopSpeech();const seq=voiceSequence;
    stopVoice.hidden=false;say('Preparing Tamil voice…');
    if(button){button.textContent='Loading';button.setAttribute('aria-pressed','true')}
    try{
      const r=await fetch('/api/chat/tamil-voice',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text:text.slice(0,3000),consent:true})});
      if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.error||'Tamil voice service failed.')}
      const blob=await r.blob();if(seq!==voiceSequence)return;
      audioUrl=URL.createObjectURL(blob);player.src=audioUrl;player.hidden=false;
      if(button)button.textContent='Playing';
      player.onended=()=>{if(seq===voiceSequence){stopSpeech();say('Voice playback finished.')}};
      try{await player.play();say('Playing Tamil voice…')}
      catch{say('Press Play on the audio controls to hear the reply.')}
    }catch(e){if(seq===voiceSequence){stopSpeech();say(e.message||'Tamil voice could not be generated.')}}
  }
  testTamil.addEventListener('click',()=>{if(onlineTamil.checked)speakOnline('வணக்கம். தமிழ் குரல் சோதனை வெற்றிகரமாக உள்ளது.',null)});
  function speak(text,button){
    if(listening)stopListening();
    stopSpeech();
    const tamil=isTamil(text);
    const voices=voiceSupported?synth.getVoices():[];
    const lang=tamil?'ta-IN':'en-IN';
    const voice=voices.find(v=>v.lang.toLowerCase()===lang.toLowerCase())||
      voices.find(v=>v.lang.toLowerCase().startsWith(lang.slice(0,2).toLowerCase()));
    if(tamil && !voice){
      if(onlineTamil.checked){speakOnline(text,button);return}
      say('No local Tamil voice found. Enable Online Tamil voice to hear this reply.');return;
    }
    if(!voiceSupported){say('Voice playback is unavailable in this browser.');return}
    const utterance=new SpeechSynthesisUtterance(text);
    utterance.lang=lang;utterance.rate=0.95;utterance.pitch=1;
    if(voice)utterance.voice=voice;
    activeUtterance=utterance;stopVoice.hidden=false;
    if(button){button.textContent='Playing';button.setAttribute('aria-pressed','true')}
    utterance.onend=()=>{if(activeUtterance===utterance){stopSpeech();say('Voice playback finished.')}};
    utterance.onerror=()=>{
      if(activeUtterance!==utterance)return;
      stopSpeech();say('Voice playback failed. Check your browser or Windows speech voices.');
    };
    try{synth.speak(utterance);say(tamil?'Speaking in Tamil…':'Speaking reply…')}
    catch{stopSpeech();say('Could not play the reply.')}
  }
  autoVoice.addEventListener('change',()=>{
    try{localStorage.setItem('placementSpeakReplies',autoVoice.checked?'1':'0')}catch{}
    if(!autoVoice.checked)stopSpeech();
    say(autoVoice.checked?'Voice replies enabled.':'Voice replies disabled.');
  });
  stopVoice.addEventListener('click',()=>{stopSpeech();say('Voice playback stopped.')});
  function bubble(text,kind){
    const n=document.createElement('div');
    n.className='pa-bubble pa-'+kind;
    const content=document.createElement('span');content.textContent=text;n.append(content);
    if(kind==='bot' && (voiceSupported || isTamil(text))){
      const read=document.createElement('button');read.type='button';read.className='pa-voice-button pa-read';
      read.textContent='Listen';read.setAttribute('aria-label','Listen to this reply');read.setAttribute('aria-pressed','false');
      read.addEventListener('click',()=>{if(read.getAttribute('aria-pressed')==='true')stopSpeech();else speak(text,read)});
      n.append(read);
    }
    messages.append(n); messages.scrollTop=messages.scrollHeight;
  }
  function stopListening(){
    if(recognition && listening){try{recognition.stop()}catch{}}
    if(recorder && recorder.state==='recording')recorder.stop();
  }
  function setListening(on){
    listening=on; mic.classList.toggle('is-listening',on);
    mic.setAttribute('aria-label',on?'Stop voice input':'Start voice input');
    mic.title=on?'Stop voice input':'Start voice input';
    mic.querySelector('span').textContent=on?'Stop':'Mic';
  }
  async function history(){
    if(loaded)return;
    try{
      const r=await fetch('/api/chat/history');
      if(r.ok){
        const rows=await r.json();
        if(rows.length){messages.replaceChildren();rows.forEach(x=>bubble(x.message,x.role==='user'?'user':'bot'))}
        loaded=true;
      }
    }catch{}
  }
  function open(){
    panel.hidden=false; launch.setAttribute('aria-expanded','true');
    launch.classList.add('is-open'); history(); input.focus();
    fetch('/api/chat/voice-capabilities').then(r=>r.ok?r.json():null).then(d=>{fallbackAvailable=!!d?.transcription}).catch(()=>{});
  }
  function hide(){
    stopListening(); stopSpeech(); panel.hidden=true; launch.setAttribute('aria-expanded','false');
    launch.classList.remove('is-open');launch.focus();
  }
  launch.addEventListener('click',()=>panel.hidden?open():hide());
  close.addEventListener('click',hide);
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!panel.hidden)hide()});
  form.addEventListener('submit',async e=>{
    e.preventDefault();const message=input.value.trim();if(!message||busy)return;
    stopListening(); busy=true;send.disabled=true;
    bubble(message,'user');input.value='';
    const thinking=document.createElement('div');thinking.className='pa-thinking';
    thinking.textContent='Assistant is responding';messages.append(thinking);messages.scrollTop=messages.scrollHeight;
    try{
      const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({message,language:language.value==='auto'?'':language.value})});
      const data=await r.json();
      if(!r.ok)throw Error(r.status===401?'Please sign in again.':data.error||'Request failed.');
      thinking.remove();bubble(data.answer||'No answer returned.','bot');
      if(data.data && Array.isArray(data.data) && data.data.length){
        const details=document.createElement('details');details.className='pa-data';
        const title=document.createElement('summary');title.textContent='View matching records';
        const pre=document.createElement('pre');pre.textContent=JSON.stringify(data.data,null,2);
        details.append(title,pre);messages.append(details);
      }
      if(autoVoice.checked && data.answer)speak(data.answer,null);else say('Ready for your next question.');
    }catch(err){thinking.remove();bubble(err.message||'Connection failed. Please try again.','bot');if(!input.value)input.value=message}
    finally{busy=false;send.disabled=false;input.focus();messages.scrollTop=messages.scrollHeight}
  });
  function voiceError(code){
    const errors={
      'not-allowed':'Microphone access was denied. Allow microphone access in the address bar and retry.',
      'service-not-allowed':'This browser blocked its speech service. Try Chrome or configure server transcription.',
      'audio-capture':'No microphone was found. Check your Windows sound input settings.',
      'network':'The browser speech service could not connect. Check your connection.',
      'no-speech':'No speech was detected. Try again closer to the microphone.'
    };
    say(errors[code]||'Voice input stopped. Check microphone permissions and try again.');
    if(fallbackAvailable && !['not-allowed','audio-capture'].includes(code))offerRecording();
  }
  let recordButton=null;
  function offerRecording(){
    if(recordButton)return;
    recordButton=document.createElement('button');recordButton.type='button';
    recordButton.className='pa-record';recordButton.textContent='Record for transcription';
    status.after(recordButton);recordButton.addEventListener('click',recordAudio);
  }
  async function recordAudio(){
    if(recorder?.state==='recording'){recorder.stop();return}
    if(!window.confirm('Record audio and send it to the configured transcription provider?'))return;
    if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){say('Audio recording requires a supported browser on localhost or HTTPS.');return}
    try{
      stream=await navigator.mediaDevices.getUserMedia({audio:true});
      recorder=new MediaRecorder(stream);const chunks=[];
      recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
      recorder.onstop=async()=>{
        stream.getTracks().forEach(t=>t.stop());setListening(false);
        recordButton.textContent='Record for transcription';say('Transcribing audio…');
        try{
          const blob=new Blob(chunks,{type:recorder.mimeType||'audio/webm'});
          const data=new FormData();data.append('audio',blob,'recording.webm');
          const r=await fetch('/api/chat/transcribe',{method:'POST',body:data});
          const result=await r.json();if(!r.ok)throw Error(result.error||'Transcription failed.');
          input.value=(input.value+' '+result.text).trim().slice(0,500);say('Transcript ready. Review it before sending.');input.focus();
        }catch(err){say(err.message)}
      };
      recorder.start();setListening(true);recordButton.textContent='Stop recording';say('Recording. Click Stop recording when finished.');
      setTimeout(()=>{if(recorder?.state==='recording')recorder.stop()},30000);
    }catch(err){stream?.getTracks().forEach(t=>t.stop());setListening(false);voiceError(err.name==='NotAllowedError'?'not-allowed':'audio-capture')}
  }
  mic.addEventListener('click',()=>{
    stopSpeech();
    if(listening){stopListening();return}
    if(!window.isSecureContext){say('Open http://127.0.0.1:5000 or an HTTPS address to use the microphone.');return}
    const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
    if(!SR){say(fallbackAvailable?'Browser speech recognition is unavailable. Use the recording option.':'Speech recognition is unavailable in this browser. Try Chrome on localhost, or use Windows voice typing (Win + H).');if(fallbackAvailable)offerRecording();return}
    try{
      recognition=new SR();recognition.lang=language.value==='ta'?'ta-IN':'en-IN';
      recognition.interimResults=true;recognition.continuous=false;
      const existing=input.value.trim();let failed=false;
      recognition.onstart=()=>{setListening(true);say('Listening… Speak now. Click Stop when finished.')};
      recognition.onresult=e=>{
        let transcript='';for(let i=0;i<e.results.length;i++)transcript+=e.results[i][0].transcript+' ';
        input.value=(existing+' '+transcript).trim().slice(0,500);
      };
      recognition.onerror=e=>{failed=true;setListening(false);voiceError(e.error)};
      recognition.onend=()=>{setListening(false);if(!failed)say(input.value?'Transcript ready. Review it before sending.':'Voice input stopped.');recognition=null};
      recognition.start();setListening(true);say('Requesting microphone access…');
    }catch{setListening(false);say('Could not start voice input. Check browser permissions and retry.');if(fallbackAvailable)offerRecording()}
  });
})();
