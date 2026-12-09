const documents = 'projects/tad-student-resources/databases/default/documents';
const email = 'eric.carlson.2@bemidjistate.edu';
const contact = '<a href="mailto:'+email+'">'+email+'</a>';
const cutoff = Date.parse('2027-01-16T06:00:00Z');
const samples = 'If yes, please email artwork samples as JPGs or PDFs to '+contact+' by <b>January 1, 2027</b>.';

async function send(id, values) {
  const fields = Object.fromEntries(Object.entries(values).map(([k,stringValue])=>[k,{stringValue}]));
  const response = await fetch('https://firestore.googleapis.com/v1/'+documents+':commit', {
    method:'POST', credentials:'omit', cache:'no-store', referrerPolicy:'no-referrer',
    headers:{'Content-Type':'application/json'}, signal:AbortSignal.timeout(20000),
    body:JSON.stringify({writes:[{
      update:{name:documents+'/comicDay2027Rsvps/'+id,fields},
      currentDocument:{exists:false},
      updateTransforms:[{fieldPath:'submittedAt',setToServerValue:'REQUEST_TIME'}]
    }]})
  });
  if (!response.ok || !(await response.json()).writeResults?.[0]?.updateTime) throw Error('Unconfirmed');
}

export function renderAttendance(main, mast, back) {
  document.title = 'BSU attendance | Comic Book in a Day!';
  main.innerHTML = `<article class="link-page cb-signup">
    <a class="cb-back" href="${back}">← Comic Book in a Day!</a>
    <header class="list-masthead">${mast}<h1>Sign up at BSU</h1>
      <p class="cb-date">Friday, January 15, 2027<span class="cb-hours">8 AM to 3 PM Central</span></p>
    </header>
    <div class="cb-box">
      <p><strong>Attendance is free if you’re not competing.</strong> This form is for the Comic Book in a Day gathering at BSU in Bemidji. To compete, also register for the online event with Noblesville Creates.</p>
      <form id="comic-attendance" method="post" action="about:blank">
        <p class="cb-hint">Name and email are required. Your answers go to the BSU event organizer for attendance and emergency contact.</p>
        <label>Your name <input name="name" autocomplete="name" required maxlength="100"></label>
        <label>Your age <input name="age" inputmode="numeric" pattern="[0-9]{1,3}" maxlength="3"></label>
        <label>Emergency contact name <input name="emergencyName" autocomplete="off" maxlength="100"></label>
        <label>Emergency contact phone number <input type="tel" name="emergencyPhone" autocomplete="off" maxlength="30"></label>
        <label>Email address <span>For you, a parent, guardian or teacher</span><input type="email" name="email" autocomplete="email" required maxlength="254"></label>
        <label>What school do you attend? <input name="school" autocomplete="organization" maxlength="150"></label>
        <fieldset><legend>Are you submitting art for a chance to win a free competition pass?</legend>
          <div class="cb-options"><label><input type="radio" name="artPass" value="yes"> Yes</label><label><input type="radio" name="artPass" value="no"> No</label></div>
          <p>${samples}</p><p>The event is free if you are not competing.</p>
        </fieldset>
        <button class="cb-submit" type="submit">Sign up to attend</button>
        <p class="cb-status" role="status" aria-live="polite" tabindex="-1"></p>
      </form>
    </div>
  </article>`;
  const form = main.querySelector('form'), status = form.querySelector('.cb-status');
  const button = form.querySelector('button');
  const close = () => {form.innerHTML='<p role="status">Attendance signup has closed. For questions, contact '+contact+'.</p>';};
  if (Date.now() >= cutoff) {close(); return;}
  let id;
  form.addEventListener('input', e=>e.target.setCustomValidity(''));
  form.addEventListener('submit', async event=>{
    event.preventDefault();
    if (button.disabled) return;
    if (Date.now() >= cutoff) {close(); return;}
    const fields = Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,v.trim()]));
    fields.artPass ||= '';
    for(const [key,ok,message] of [
      ['name',fields.name,'Enter your name.'],
      ['email',/^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$/.test(fields.email),'Enter an email address with a complete domain.'],
      ['emergencyPhone',!fields.emergencyPhone || (/^[0-9 +().#-]+$/.test(fields.emergencyPhone) && /[0-9]/.test(fields.emergencyPhone)),'Enter a phone number, including the area code.']
    ]) if (!ok) {
      form.elements[key].setCustomValidity(message);
      form.elements[key].reportValidity(); return;
    }
    const controls = [...form.querySelectorAll('input,button')];
    controls.forEach(c=>c.disabled=true);
    status.textContent='Saving your signup…';
    try {
      id ||= crypto.randomUUID();
      await send(id,fields);
    } catch {
      status.innerHTML='We couldn’t confirm your signup. Try again, or contact '+contact+'.';
      controls.forEach(c=>c.disabled=false);
      status.focus();
      return;
    }
    const box = form.parentElement;
    box.innerHTML='<h2 tabindex="-1">You’re on the BSU list!</h2><p>Your attendance signup is saved. It does not enter you in the competition.</p>'+
      (fields.artPass==='yes'?'<p>For the free pass, email your JPGs or PDFs to '+contact+' by January 1, 2027.</p>':'')+
      '<a class="cb-back" href="'+back+'">Back to competition links →</a>';
    box.querySelector('h2').focus();
  });
}
