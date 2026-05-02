$(document).ready(function(){

    // Modal manager for alts
    $(document).on("click", ".btn-open-alts-modal", function() {
        $(".modal-header#characterName").html("Alts for " + $(this).data('title'));
        $(".modal-body #altsTable").empty();
        var alts = $(this).data('content').split('|');
        console.log(alts);
        alts.forEach(function(alt) {
            $(".modal-body #altsTable").append("<tr><td>" + alt + "</td></tr>")
        })
    })

    // Modal manager for mail
    $(document).on("click", ".btn-mail-dialog-modal", function() {
        $("#mailConfirm .modal-header#mailDialogTitle").html("Send inactivity mail to " + $(this).data('character') + "?");
        $("#mailConfirm #mailConfirmButton").attr("data-id", $(this).data('id')).attr("data-character", $(this).data('character'));
        $("#mailConfirm").attr("data-character", $(this).data('character'));
    })

    $(document).on("click", "#mailConfirmButton", function() {
        var characterName = $(this).attr('data-character');
        var memberID = $(this).attr('data-id');
        const csrftoken = $('[name="csrfmiddlewaretoken"]').attr('value');
        const data = {
            subject: $("#mailTitle").val(),
            body: $("#mailBody")[0].value,
        }
        fetch(`/corproster/member/${memberID}/sendmail/`, {
            method: 'POST',
            headers: {
                "X-CSRFToken": csrftoken,
            },
            credentials: 'same-origin', // Do not send CSRF token to another domain.
            body: JSON.stringify(data)
        }).then(response => {
            if (!response.ok) {
                throw new Error(`HTTP error! Status: ${response.status}`);
            }
            return response.text(); // This returns a Promise
        }).then(text => {
            console.log(text)
            bootoast.toast({
                message: `Mail successfully to ${characterName}`,
                type: 'success',
                position: 'top-center',
                icon: null,
                timeout: 3,
                animationDuration: 300,
                dismissible: true
            });
            const ele = $(`#table-mains td[data-sort='${characterName}'] ~ td.cell-notified`);
            ele.html("<i class='fas fa-check-circle text-danger'></i>");
        }).catch(error => {
            console.error('Error sending mail: ', error);
            bootoast.toast({
                message: `Mail sending failed: ${error}`,
                type: 'danger',
                position: 'top-center',
                icon: null,
                timeout: 3,
                animationDuration: 300,
                dismissible: true
            });
        });
    })

    // Settings - TODO move to local.py
    const inactiveDaysWarn = 21
    const inactiveDaysMax = 30
    const differenceDaysMax = 7

    // Setup - add a text input to each footer cell
    $('#table-mains thead .search-sort').each( function () {
        var title = $(this).text();
        $(this).find('div').html( '<input type="text" placeholder="Search '+title+'" />' );
    } );

    var table = $('#table-mains').DataTable({
        "columnDefs": [
            { "sortable": false, "targets": 'table-main-edit' },
            { "sortable": false, "targets": 'table-main-notes' },
            { "targets": [9], render: (data, type, row) => {
                const joined = new Date(row[3]['@data-sort'])
                const lastIngame = new Date(row[4]['@data-sort'])
                const lastPf = new Date(row[5]['@data-sort'])
                const lastMumble = new Date(row[6]['@data-sort'])

                const ingameDaysAgo = Math.round(Math.abs(new Date() - lastIngame) / (1000 * 60 * 60 * 24))
                const onPfDaysAgo = Math.round(Math.abs(new Date() - lastPf) / (1000 * 60 * 60 * 24))
                const onMumbleDaysAgo = Math.round(Math.abs(new Date() - lastMumble) / (1000 * 60 * 60 * 24))

                var outputString = ""

                if (ingameDaysAgo > inactiveDaysMax) {
                    outputString = outputString + "<p class='text-danger'>Inactive for " + ingameDaysAgo + " days. </p>"
                } else if (ingameDaysAgo > inactiveDaysWarn) {
                    outputString = outputString + "<p class='text-warning'>Inactive for " + ingameDaysAgo + " days. </p>"
                }

                if (onPfDaysAgo - ingameDaysAgo > differenceDaysMax) {
                    outputString = outputString + "<p class='text-danger'>Not using Pathfinder. </p>"
                }

                if (onMumbleDaysAgo - ingameDaysAgo > differenceDaysMax) {
                    outputString = outputString + "<p class='text-danger'>Not using Mumble. </p>"
                }
                
                return outputString
            }}
        ],
        "stateSave": false,
        "stateDuration": 0,
        "rowCallback": (row, data) => {
            var lastIngameCell = $('td:eq(4)', row)[0]
            const lastIngame = new Date(lastIngameCell.dataset.sort)
            const ingameDaysAgo = Math.round(Math.abs(new Date() - lastIngame) / (1000 * 60 * 60 * 24))
            
            if (ingameDaysAgo > inactiveDaysMax) {
                lastIngameCell.classList.add('text-danger')
            } else if (ingameDaysAgo > inactiveDaysWarn) {
                lastIngameCell.classList.add('text-warning')
            }

            var lastOnPfCell = $('td:eq(5)', row)[0]
            const lastPf = new Date(lastOnPfCell.dataset.sort)
            const onPfDaysAgo = Math.round(Math.abs(new Date() - lastPf) / (1000 * 60 * 60 * 24))
            
            if (onPfDaysAgo > inactiveDaysMax) {
                lastOnPfCell.classList.add('text-danger')
            } else if (onPfDaysAgo > inactiveDaysWarn) {
                lastOnPfCell.classList.add('text-warning')
            }

            var lastOnMumbleCell = $('td:eq(6)', row)[0]
            const lastMumble = new Date(lastOnMumbleCell.dataset.sort)
            const onMumbleDaysAgo = Math.round(Math.abs(new Date() - lastMumble) / (1000 * 60 * 60 * 24))
            
            if (onMumbleDaysAgo > inactiveDaysMax) {
                lastOnMumbleCell.classList.add('text-danger')
            } else if (onMumbleDaysAgo > inactiveDaysWarn) {
                lastOnMumbleCell.classList.add('text-warning')
            }
        }
    });


    // Apply the search
    table.columns('.search-sort').every( function () {
        var that = this;
        $( 'input', this.header() ).on( 'keyup change', function () {
        if ( that.search() !== this.value ) {
                that
                    .search( this.value )
                    .draw();
            }
        });
    });
});